# AI-Powered Integration Builder

**Turn API documentation into secure, tested and deployable SaaS integrations using AI.**

An AI-powered platform that automates SaaS integration development by analyzing API documentation, generating integration code, validating security, running sandbox tests and managing controlled deployments through human approval workflows.

---

## Overview

Integrating SaaS applications traditionally requires developers to understand different API structures, authentication mechanisms, pagination strategies, rate limits and error-handling patterns.

The AI-Powered Integration Builder simplifies this process by allowing users to provide an API documentation URL and automatically generate the integration components.

The platform uses Google Gemini to understand API documentation and generate integration code, while deterministic security checks and sandbox testing help ensure that generated code meets defined safety requirements.

Calendly is the primary worked example.

## Key Features

### 1. AI-Powered API Documentation Analysis
- Accepts API documentation URLs.
- Extracts API base URLs and authentication methods.
- Identifies available endpoints.
- Understands pagination and rate-limit strategies.
- Identifies user and usage-related data retrieval capabilities.

### 2. Automated Integration Code Generation

Generates seven integration components:

| Component | Functionality |
|---|---|
| API Client | Handles HTTP communication |
| Authentication | Configures API authentication |
| Users | Retrieves user information |
| Usage | Retrieves usage-related information |
| Pagination | Handles paginated API responses |
| Error Handling | Implements retries and exception handling |
| Logging | Provides structured logs with secret masking |

### 3. Automated Security Validation

Generated code passes through deterministic static validation before execution.

Security checks include:
- Hardcoded secret detection.
- Allowed-host validation.
- Read-only request enforcement.
- Approved library restrictions.
- Dangerous function detection.
- Python syntax validation.
- Required file and interface validation.

An additional AI review evaluates the generated code.

### 4. Isolated Sandbox Testing

The platform tests generated integrations in a restricted execution environment.

The sample Calendly integration includes 10 automated test scenarios covering:

- Authentication.
- User retrieval.
- Pagination.
- Rate-limit handling.
- Server errors and retries.
- Logging and secret masking.
- Write-operation prevention.

The initial sample test intentionally identifies a pagination bug, demonstrating the AI-assisted correction workflow.

### 5. Human-in-the-Loop AI Code Correction

When a test fails:
1. AI analyzes the failure.
2. AI proposes a code correction.
3. The platform displays the proposed changes.
4. A human reviews the diff.
5. Changes are applied only after approval.
6. Tests are executed again.

### 6. Controlled Deployment Workflow

The deployment process follows two stages:

**Sandbox Deployment**
- Deploys validated integration code.
- Allows controlled testing.
- Records deployment activity.

**Production Deployment**
- Requires a separate approver.
- Uses separate production credentials.
- Prevents builders from approving their own deployments.
- Maintains an audit trail of important actions.

---

## System Architecture

```text
              USER
                |
                v
       React + Vite Frontend
                |
                v
        FastAPI Backend
                |
        +-------+-------+
        |               |
        v               v
   Gemini AI       Documentation
   Integration      Analysis
        |
        v
   Code Generation
        |
        v
 Static Security Validator
        |
        v
   AI Code Review
        |
        v
   Sandbox Testing
        |
        v
   Test Results
        |
        v
 AI-Assisted Code Fix
        |
        v
 Human Approval
        |
        v
 Sandbox Deployment
        |
        v
 Production Approval
        |
        v
 Production Deployment
        |
        v
     Audit Logs
```

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend | Python, FastAPI |
| AI Model | Google Gemini |
| AI SDK | google-genai |
| API Communication | HTTPX |
| Code Validation | Python AST, Regex |
| Testing | Pytest, FastAPI TestClient |
| Security | Static validation, encrypted token vault |
| Version Control | Git, GitHub |
| Frontend Hosting | Vercel |
| Backend Hosting | Render |

## Project Structure

```text
AI-powered-integration-platform/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── ai/
│   │   ├── services/
│   │   ├── security/
│   │   └── sandbox/
│   │
│   ├── tests/
│   │   └── test_flow.py
│   │
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── api.js
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   └── styles.css
│   │
│   ├── package.json
│   └── vite.config.js
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── SECURITY.md
│   ├── AI_MODEL.md
│   └── SUBMISSION.md
│
├── .gitignore
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11 or newer
- Node.js 18 or newer
- npm
- Git
- Google Gemini API key (optional for sample mode)

### 1. Clone the Repository

```bash
git clone https://github.com/adwaitha-t/AI-powered-integration-platform.git

cd AI-powered-integration-platform
```

### 2. Set Up the Backend

Navigate to the backend directory:

```bash
cd backend
```

Create a virtual environment:

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3 -m venv .venv

source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Add your Gemini API key to the `.env` file:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.8-flash
SANDBOX_TARGET=fake
