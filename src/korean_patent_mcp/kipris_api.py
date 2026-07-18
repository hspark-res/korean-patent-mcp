"""
KIPRIS API Client for MCP Server
한국 특허정보 검색서비스 API 클라이언트
"""

import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import defusedxml.ElementTree as ET
import httpx

KST = ZoneInfo("Asia/Seoul")
SEARCH_CACHE_SECONDS = 24 * 60 * 60
DETAIL_CACHE_SECONDS = 30 * 24 * 60 * 60
CITATION_CACHE_SECONDS = 7 * 24 * 60 * 60


def _default_state_path() -> Path:
    cache_root = Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache"))
    return cache_root / "korean-patent-mcp"


class MonthlyRequestLimitError(RuntimeError):
    """Raised before a request would exceed the configured local monthly budget."""


class RequestStore:
    """Lustre-compatible file cache and conservative request counter."""

    def __init__(self, path: Path, monthly_budget: int):
        self.path = Path(path).expanduser()
        self.monthly_budget = monthly_budget
        self.cache_path = self.path / "responses"
        self.usage_path = self.path / "usage"
        for directory in (self.path, self.cache_path, self.usage_path):
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(directory, 0o700)

    @staticmethod
    def _month_key() -> str:
        return datetime.now(KST).strftime("%Y-%m")

    def get_cached(self, cache_key: str) -> Optional[bytes]:
        cache_file = self.cache_path / f"{cache_key}.cache"
        try:
            data = cache_file.read_bytes()
            expiry_text, response = data.split(b"\n", 1)
            if float(expiry_text) <= time.time():
                cache_file.unlink(missing_ok=True)
                return None
            return response
        except (FileNotFoundError, ValueError):
            cache_file.unlink(missing_ok=True)
            return None

    def put_cached(self, cache_key: str, response: bytes, ttl_seconds: int) -> None:
        cache_file = self.cache_path / f"{cache_key}.cache"
        temporary = self.cache_path / f".{cache_key}.{os.getpid()}.{time.time_ns()}.tmp"
        payload = f"{time.time() + ttl_seconds}\n".encode("ascii") + response
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, cache_file)
            os.chmod(cache_file, 0o600)
        finally:
            temporary.unlink(missing_ok=True)

    def reserve_request(self, endpoint: str) -> int:
        month_key = self._month_key()
        month_path = self.usage_path / month_key
        month_path.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(month_path, 0o700)
        record = f"{datetime.now(KST).isoformat()}\t{endpoint}\n".encode("utf-8")
        for slot in range(1, self.monthly_budget + 1):
            slot_path = month_path / f"{slot:04d}.request"
            try:
                descriptor = os.open(slot_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                continue
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(record)
                stream.flush()
                os.fsync(stream.fileno())
            return slot
        raise MonthlyRequestLimitError(
            f"로컬 월간 KIPRIS 호출 안전한도 {self.monthly_budget}회를 모두 사용했습니다."
        )

    def usage_stats(self) -> Dict[str, Any]:
        month_key = self._month_key()
        now = time.time()
        month_path = self.usage_path / month_key
        used = sum(1 for _ in month_path.glob("*.request")) if month_path.exists() else 0
        cached = 0
        for cache_file in self.cache_path.glob("*.cache"):
            try:
                expiry_text = cache_file.read_bytes().split(b"\n", 1)[0]
                if float(expiry_text) > now:
                    cached += 1
                else:
                    cache_file.unlink(missing_ok=True)
            except (OSError, ValueError):
                cache_file.unlink(missing_ok=True)
        return {
            "month": month_key,
            "local_network_requests": used,
            "monthly_budget": self.monthly_budget,
            "remaining_local_budget": max(self.monthly_budget - used, 0),
            "active_cache_entries": cached,
            "state_path": str(self.path),
        }


@dataclass
class KiprisConfig:
    """KIPRIS API 설정"""

    api_key: str
    base_url: str = "https://plus.kipris.or.kr/openapi/rest"
    timeout: int = 30
    max_retries: int = 3
    monthly_budget: int = 950
    state_path: Path = field(default_factory=_default_state_path)

    @classmethod
    def from_env(cls) -> "KiprisConfig":
        """환경변수에서 설정 로드"""
        api_key = os.getenv("KIPRIS_API_KEY", "")
        if not api_key:
            raise ValueError(
                "KIPRIS_API_KEY 환경변수가 설정되지 않았습니다. "
                "MCP 프로세스 환경에 KIPRIS_API_KEY를 설정하세요."
            )
        try:
            monthly_budget = int(os.getenv("KIPRIS_MONTHLY_BUDGET", "950"))
        except ValueError as exc:
            raise ValueError("KIPRIS_MONTHLY_BUDGET는 정수여야 합니다.") from exc
        if not 1 <= monthly_budget <= 1000:
            raise ValueError("KIPRIS_MONTHLY_BUDGET는 1 이상 1000 이하여야 합니다.")
        return cls(api_key=api_key, monthly_budget=monthly_budget)


class KiprisAPIClient:
    """KIPRIS API 클라이언트"""

    # API 엔드포인트
    ENDPOINTS = {
        "applicant_search": "/patUtiModInfoSearchSevice/applicantNameSearchInfo",
        "application_search": "/patUtiModInfoSearchSevice/applicationNumberSearchInfo",
        "citing_info": "/CitingService/citingInfo",
        "patent_info": "/patUtiModInfoSearchSevice/applicationNumberSearchInfo",
        "cpc_info": "/patUtiModInfoSearchSevice/patentCpcInfo",
        "inventor_info": "/patUtiModInfoSearchSevice/patentInventorInfo",
        "reject_decision": "/IntermediateDocumentOPService/rejectDecisionInfo",
    }

    def __init__(
        self,
        config: Optional[KiprisConfig] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        """
        초기화

        Args:
            config: KIPRIS API 설정 (None이면 환경변수에서 로드)
        """
        self.config = config or KiprisConfig.from_env()
        self.store = RequestStore(self.config.state_path, self.config.monthly_budget)
        self._request_lock = asyncio.Lock()
        self.client = httpx.AsyncClient(
            timeout=self.config.timeout,
            follow_redirects=False,
            transport=transport,
        )

    async def close(self):
        """HTTP 클라이언트 종료"""
        await self.client.aclose()

    async def _make_request(
        self,
        endpoint: str,
        params: Dict[str, Any],
        cache_ttl_seconds: int,
    ) -> Optional[ET.Element]:
        """
        API 요청 실행

        Args:
            endpoint: API 엔드포인트
            params: 요청 파라미터

        Returns:
            XML 루트 엘리먼트 또는 None
        """
        normalized_params = {key: str(value) for key, value in params.items()}
        cache_payload = json.dumps(
            {"endpoint": endpoint, "params": normalized_params},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        cache_key = hashlib.sha256(cache_payload).hexdigest()

        async with self._request_lock:
            cached = self.store.get_cached(cache_key)
            if cached is not None:
                return ET.fromstring(cached)

            url = f"{self.config.base_url}{endpoint}"
            request_params = {**normalized_params, "accessKey": self.config.api_key}

            for attempt in range(self.config.max_retries):
                self.store.reserve_request(endpoint)
                try:
                    response = await self.client.get(url, params=request_params)
                except httpx.TimeoutException:
                    if attempt == self.config.max_retries - 1:
                        raise
                    continue

                if response.status_code >= 500 and attempt < self.config.max_retries - 1:
                    continue
                if response.status_code != 200:
                    raise RuntimeError(f"KIPRIS API 응답 오류: {response.status_code}")
                if len(response.content) > 10 * 1024 * 1024:
                    raise ValueError("KIPRIS API 응답이 허용 크기를 초과했습니다.")
                try:
                    root = ET.fromstring(response.content)
                except ET.ParseError as exc:
                    raise ValueError(f"XML 파싱 오류: {exc}") from exc

                result_code = root.findtext(".//resultCode")
                if result_code and result_code != "00":
                    result_message = root.findtext(".//resultMsg") or "알 수 없는 API 오류"
                    raise RuntimeError(f"KIPRIS API 오류 {result_code}: {result_message}")

                self.store.put_cached(cache_key, response.content, cache_ttl_seconds)
                return root

        return None

    def get_usage_stats(self) -> Dict[str, Any]:
        """Return local usage and cache statistics without calling KIPRIS."""
        return self.store.usage_stats()

    # =========================================================================
    # Core Tools
    # =========================================================================

    async def search_patents_by_applicant(
        self, applicant_name: str, page: int = 1, page_size: int = 20, status: str = ""
    ) -> Dict[str, Any]:
        """
        출원인명으로 특허 검색

        Args:
            applicant_name: 출원인명 (예: "삼성전자", "충북대학교 산학협력단")
            page: 페이지 번호 (1부터 시작)
            page_size: 페이지당 결과 수 (최대 500)
            status: 상태 필터 (A: 공개, R: 등록, J: 거절, 빈값: 전체)

        Returns:
            검색 결과 딕셔너리
        """
        params = {
            "applicant": applicant_name,
            "docsStart": str(page),
            "docsCount": str(min(page_size, 500)),
            "patent": "true",
            "utility": "false",
            "lastvalue": status,
        }

        root = await self._make_request(
            self.ENDPOINTS["applicant_search"],
            params,
            SEARCH_CACHE_SECONDS,
        )

        if root is None:
            return {"patents": [], "total_count": 0, "page": page}

        # 전체 건수
        total_elem = root.find(".//TotalSearchCount")
        total_count = int(total_elem.text) if (total_elem is not None and total_elem.text) else 0

        # 특허 정보 추출
        patents = []
        for item in root.findall(".//PatentUtilityInfo"):
            patent = self._parse_patent_info(item)
            patents.append(patent)

        return {
            "patents": patents,
            "total_count": total_count,
            "page": page,
            "page_size": len(patents),
            "has_more": (page * page_size) < total_count,
            "next_page": page + 1 if (page * page_size) < total_count else None,
        }

    async def get_patent_detail(self, application_number: str) -> Optional[Dict[str, Any]]:
        """
        출원번호로 특허 상세 정보 조회

        Args:
            application_number: 출원번호 (예: "1020200123456")

        Returns:
            특허 상세 정보 딕셔너리
        """
        params = {"applicationNumber": application_number, "docsStart": "1"}

        root = await self._make_request(
            self.ENDPOINTS["patent_info"],
            params,
            DETAIL_CACHE_SECONDS,
        )

        if root is None:
            return None

        item = root.find(".//PatentUtilityInfo")
        if item is None:
            return None

        return self._parse_patent_info(item, detailed=True)

    async def get_citing_patents(self, application_number: str) -> List[Dict[str, Any]]:
        """
        특정 특허를 인용한 후행 특허 조회

        Args:
            application_number: 기준 특허의 출원번호

        Returns:
            인용 특허 목록
        """
        params = {"standardCitationApplicationNumber": application_number}

        root = await self._make_request(
            self.ENDPOINTS["citing_info"],
            params,
            CITATION_CACHE_SECONDS,
        )

        if root is None:
            return []

        citing_patents = []
        for item in root.findall(".//citingInfo"):
            citing_info = {
                "citing_application_number": self._get_text(item, "ApplicationNumber"),
                "standard_citation_number": self._get_text(
                    item, "StandardCitationApplicationNumber"
                ),
                "status_code": self._get_text(item, "StandardStatusCode"),
                "status_name": self._get_text(item, "StandardStatusCodeName"),
                "citation_type_code": self._get_text(item, "CitationLiteratureTypeCode"),
                "citation_type_name": self._get_text(item, "CitationLiteratureTypeCodeName"),
            }
            citing_patents.append(citing_info)

        return citing_patents

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _parse_patent_info(self, item: ET.Element, detailed: bool = False) -> Dict[str, Any]:
        """특허 정보 XML 엘리먼트 파싱"""
        patent = {
            "application_number": self._get_text(item, "ApplicationNumber"),
            "application_date": self._get_text(item, "ApplicationDate"),
            "title": self._get_text(item, "InventionName"),
            "applicant": self._get_text(item, "Applicant"),
            "registration_status": self._get_text(item, "RegistrationStatus"),
        }

        # 공개 정보
        patent["opening_number"] = self._get_text(item, "OpeningNumber")
        patent["opening_date"] = self._get_text(item, "OpeningDate")

        # 등록 정보
        patent["registration_number"] = self._get_text(item, "RegistrationNumber")
        patent["registration_date"] = self._get_text(item, "RegistrationDate")

        if detailed:
            patent["abstract"] = self._get_text(item, "Abstract")
            patent["ipc_number"] = self._get_text(item, "InternationalpatentclassificationNumber")

        return patent

    @staticmethod
    def _get_text(element: ET.Element, tag: str) -> Optional[str]:
        """XML 엘리먼트에서 텍스트 추출"""
        child = element.find(tag)
        if child is not None and child.text:
            return child.text.strip()
        return None


# =========================================================================
# Future Works (Extended Tools) - TODO
# =========================================================================
#
# 아래 기능들은 향후 구현 예정:
#
# 1. get_cpc_codes(application_number: str) -> List[str]
#    - CPC(협동특허분류) 코드 조회
#    - 엔드포인트: /patUtiModInfoSearchSevice/patentCpcInfo
#
# 2. get_inventors(application_number: str) -> List[str]
#    - 발명자 정보 조회
#    - 엔드포인트: /patUtiModInfoSearchSevice/patentInventorInfo
#
# 3. check_rejection_status(application_number: str) -> bool
#    - 특허 거절 여부 확인
#    - lastvalue='J' 파라미터로 조회
#
# 4. analyze_rejection_reason(b_app_num: str, p_numbers: set) -> Dict
#    - 거절결정서에서 선행특허 분석
#    - 엔드포인트: /IntermediateDocumentOPService/rejectDecisionInfo
#
# =========================================================================
