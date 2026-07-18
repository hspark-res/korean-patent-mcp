# 🇰🇷 Korean Patent MCP

> **[한국어 문서는 아래에 있습니다](#-기능) / Korean documentation below**

## Security-hardened stdio fork

The default `secure-stdio` branch of `hspark-res/korean-patent-mcp` is a local-only fork based on upstream commit `6fff5ddb8da9e8e890496b7cd8bda4211a95d302`. It keeps the upstream MIT license and history while applying the security changes documented in `LOCAL_SECURITY_NOTES.md`.

This branch supports MCP over local `stdio` only. The upstream Smithery and public HTTP modes are intentionally removed.

```bash
git clone https://github.com/hspark-res/korean-patent-mcp.git
cd korean-patent-mcp
uv sync --locked --no-dev
codex mcp add korean-patent -- "$PWD/.venv/bin/korean-patent-mcp"
```

Set `KIPRIS_API_KEY` in the environment that launches Codex, then restart Codex. Do not commit the key or place it in a project `.env` file.

### Request budget and cache

- KIPRIS Plus gives free accounts 1,000 calls per month across API products.
- This fork defaults to a conservative local budget of 950 network requests per KST month.
- Identical responses are cached locally: applicant search for 1 day, patent detail for 30 days, and citing-patent results for 7 days.
- Cache hits do not consume the local budget. Every retry and failed network attempt is counted conservatively.
- State is stored without SQLite under `~/.cache/korean-patent-mcp/` using atomic files compatible with Lustre.
- `kipris_get_local_usage` reports this MCP's local count. It cannot see calls made by other programs using the same KIPRIS account.
- Set `KIPRIS_MONTHLY_BUDGET` to a value from 1 to 1000 to lower the local cap.

The historical upstream documentation below may mention Smithery or HTTP deployment; those modes do not apply to this branch.

MCP (Model Context Protocol) server for KIPRIS (Korean Intellectual Property Rights Information Service) API.

## English Documentation

### Overview

This MCP server enables AI assistants (Claude Desktop, Cursor, Windsurf, etc.) to search and analyze Korean patents through natural language queries. It connects to the official KIPRIS Plus Open API provided by the Korean Intellectual Property Office (KIPO).

### Features

| Tool | Description |
|------|-------------|
| `kipris_search_patents` | Search patents by applicant name |
| `kipris_get_patent_detail` | Get detailed patent information by application number |
| `kipris_get_citing_patents` | Find patents that cite a specific patent |

### Quick Start

```bash
# Install via Smithery (recommended)
npx -y @smithery/cli install korean-patent-mcp --client claude

# Or install via uv
uv pip install git+https://github.com/Tech-curator/korean-patent-mcp.git
```

### Requirements

- Python 3.10+
- KIPRIS Plus Open API Key ([Get your key here](https://plus.kipris.or.kr))

### Configuration

Set the `KIPRIS_API_KEY` environment variable:

```bash
export KIPRIS_API_KEY="your_api_key_here"
```

Or add to your MCP client configuration:

```json
{
  "mcpServers": {
    "korean-patent": {
      "command": "uv",
      "args": ["run", "korean-patent-mcp"],
      "env": {
        "KIPRIS_API_KEY": "your_api_key_here"
      }
    }
  }
}
```

### Example Queries

- "Search for Samsung Electronics' registered patents"
- "Get details for patent application number 1020200123456"
- "Find patents that cite application 1020180056789"

---

## 한국어 문서

한국 특허정보 검색서비스(KIPRIS) API를 위한 MCP(Model Context Protocol) 서버입니다.

Claude Desktop, Cursor, Windsurf 또는 다른 MCP 클라이언트와 연동하여 자연어로 한국 특허를 검색하고 분석할 수 있습니다.

[![Smithery](https://smithery.ai/badge/korean-patent-mcp)](https://smithery.ai/server/korean-patent-mcp)

## ✨ 기능

### Core Tools

| Tool | 설명 |
|------|------|
| `kipris_search_patents` | 출원인명으로 특허 검색 |
| `kipris_get_patent_detail` | 출원번호로 특허 상세 정보 조회 |
| `kipris_get_citing_patents` | 특정 특허를 인용한 후행 특허 조회 |

### Extended Tools (향후 구현 예정)

- [ ] `kipris_get_cpc_codes` - CPC 분류 코드 조회
- [ ] `kipris_get_inventors` - 발명자 정보 조회
- [ ] `kipris_check_rejection` - 거절 여부 확인
- [ ] `kipris_analyze_rejection_reason` - 거절 사유 분석

## 🚀 설치 방법

### 방법 1: Smithery를 통한 설치 (권장)

```bash
# Smithery CLI 설치 (처음 한 번만)
npm install -g @smithery/cli

# Korean Patent MCP 서버 설치
smithery install korean-patent-mcp --client claude
```

### 방법 2: uv를 사용한 로컬 설치

```bash
# 저장소 클론
git clone https://github.com/khreat/korean-patent-mcp.git
cd korean-patent-mcp

# uv로 설치 (권장)
uv pip install -e .

# 또는 pip으로 설치
pip install -e .
```

### 요구사항

- Python 3.10+
- KIPRIS Plus Open API 키 ([발급 사이트](https://plus.kipris.or.kr))

## 🔧 설정

### API 키 설정

`.env` 파일을 생성하고 API 키를 설정합니다:

```bash
echo "KIPRIS_API_KEY=your_api_key_here" > .env
```

또는 환경변수로 설정:

```bash
export KIPRIS_API_KEY="your_api_key_here"
```

## 🔌 클라이언트 연동

### Claude Desktop

`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) 또는 
`%APPDATA%\Claude\claude_desktop_config.json` (Windows) 파일을 편집합니다:

```json
{
  "mcpServers": {
    "korean-patent": {
      "command": "uv",
      "args": ["run", "korean-patent-mcp"],
      "env": {
        "KIPRIS_API_KEY": "your_api_key_here"
      }
    }
  }
}
```

### Cursor / Windsurf

MCP 설정에서 다음을 추가합니다:

```json
{
  "korean-patent": {
    "command": "uv",
    "args": ["run", "korean-patent-mcp"],
    "env": {
      "KIPRIS_API_KEY": "your_api_key_here"
    }
  }
}
```

## 📖 사용 예시

Claude Desktop에서 다음과 같이 질문할 수 있습니다:

### 특허 검색
```
삼성전자가 출원한 특허 중 등록된 것들을 보여줘
```

```
충북대학교 산학협력단의 최근 특허를 검색해줘
```

### 특허 상세 정보
```
출원번호 1020200123456의 특허 상세 정보를 알려줘
```

### 인용 특허 분석
```
출원번호 1020180056789를 인용한 특허들을 찾아줘
```

## 🧪 개발 & 테스트

### MCP Inspector로 테스트

```bash
npx @modelcontextprotocol/inspector uv run korean-patent-mcp
```

### Smithery Dev 모드

```bash
smithery dev
```

## 📁 프로젝트 구조

```
korean-patent-mcp/
├── pyproject.toml          # 패키지 설정 (uv/pip 호환)
├── smithery.yaml           # Smithery 배포 설정
├── README.md
├── .env.example
└── src/
    └── korean_patent_mcp/
        ├── __init__.py
        ├── server.py       # MCP 서버 & Tool 정의
        └── kipris_api.py   # KIPRIS API 클라이언트
```

## 🔍 API 응답 형식

모든 Tool은 `response_format` 파라미터를 지원합니다:

- `markdown` (기본값): 사람이 읽기 좋은 형식
- `json`: 프로그래밍 처리에 적합한 구조화된 형식

## ⚠️ 주의사항

- KIPRIS API는 호출 제한이 있을 수 있습니다
- 대량 검색 시 페이지네이션을 활용하세요
- API 키는 절대 공개 저장소에 커밋하지 마세요

## 📝 라이선스

MIT License

## 🤝 기여

버그 리포트, 기능 제안, PR 모두 환영합니다!

## 📞 Contact

- **Tech Curator**: [https://techcurator.kr](https://techcurator.kr)
- **DiME**: [https://www.dime.kr](https://www.dime.kr)
- **E-mail**: jkh25@techcurator.kr / ceo@techcurator.kr
---

Made with ❤️ for Korean patent research
