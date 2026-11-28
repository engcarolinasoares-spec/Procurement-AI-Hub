# Procurement AI Hub

**Multi-Agent Procurement Management Platform**  
*Supplier Lifecycle Management / Supplier Blocking*

## 1. Project Overview

Procurement AI Hub is an academic prototype that demonstrates how Agentic AI can support procurement service activities through a controlled, multi-agent workflow.

The project focuses on one end-to-end business process: **Supplier Blocking**. It combines conversational AI, specialist agents, deterministic Python business rules, role-based permissions, human approval, controlled execution and audit logging.

The application uses synthetic procurement data stored in Excel workbooks. It does not connect to SAP or any other live ERP system.

### Objectives

The prototype demonstrates how multiple AI agents can coordinate a procurement workflow while keeping critical business decisions under deterministic application control.

The main capabilities are:

- Answering procurement policy and procedure questions using Retrieval-Augmented Generation (RAG).
- Investigating supplier and purchase-order information.
- Validating supplier ownership, status, type and purchase-order completeness.
- Applying automatic or human approval routes according to supplier type.
- Executing supplier blocking only after the required validations and approvals.
- Recording workflow events for traceability.
- Inspecting incoming user messages for prompt-injection, jailbreak and other security risks.

## 2. Business Workflow and Rules

The application has two simulated user roles:

- **Requestor:** can ask procurement questions, investigate suppliers, submit blocking requests for suppliers they originally created, and view their own requests.
- **Service Team:** can review blocking requests, approve or reject eligible TYPE_2 requests, and inspect requests requiring attention.

The main business rules are:

| Area | Rule |
|---|---|
| Supplier ownership | Only the original creator of a supplier can request its blocking. |
| Supplier status | Only ACTIVE suppliers can proceed. Already BLOCKED suppliers are not processed again. INACTIVE or invalid supplier statuses require attention. |
| Purchase orders | Every purchase order must be fully invoiced before blocking. Any outstanding amount prevents blocking. |
| TYPE_1 suppliers | Automatically approved after all eligibility validations pass. |
| TYPE_2 suppliers | Require explicit human approval from the Service Team after all validations pass. |
| Rejection | A Service Team rejection requires a reason. |
| Data integrity | Missing, inconsistent or unavailable supplier or purchase-order information stops the workflow. |
| Execution | Eligibility, permissions and approval requirements are rechecked before the supplier status is changed. |

The workflow produces controlled outcomes such as `COMPLETED`, `DENIED`, `NEEDS_ATTENTION`, `PENDING_SERVICE_REVIEW`, `REJECTED` and `ALREADY_BLOCKED`.

## 3. Multi-Agent Architecture

All conversational requests enter through the **Orchestrator Agent**, which classifies user intent, manages the conversation and delegates tasks to specialist agents.

| Agent | Main responsibility |
|---|---|
| Orchestrator Agent | Coordinates the workflow, identifies user intent and delegates tasks. |
| Policy and Guidelines Agent | Answers procurement questions using retrieved policy and procedure documents. |
| Supplier Status Agent | Investigates supplier and purchase-order information without modifying business data. |
| Supplier Blocking Agent | Coordinates the blocking workflow using deterministic validations and controlled tools. |

The agents communicate through structured Pydantic models. The Orchestrator coordinates their activities but does not independently make supplier-blocking eligibility decisions or human approval decisions.

### Technical Implementation

The main technologies and components are:

| Component | Technology / implementation |
|---|---|
| Programming language | Python 3.12 |
| User interface | Streamlit |
| Agent framework | Pydantic AI |
| Tool protocol | FastMCP / Model Context Protocol (MCP) |
| Structured data validation | Pydantic |
| Business rules | Deterministic Python functions |
| Procurement data | Excel workbooks using openpyxl |
| Knowledge retrieval | ChromaDB persistent vector store |
| Embeddings | OpenAI `text-embedding-3-small` |
| Language model | OpenAI `gpt-4.1-mini` by default, configurable through environment variables |
| Automated testing | pytest |

The RAG component retrieves relevant content from Markdown procurement documents stored in `knowledge_base/documents/`. The retrieved information is used by the Policy and Guidelines Agent to answer procurement questions.

The MCP server provides structured tools for supplier, purchase-order, blocking-request and controlled execution operations. Business-critical validations and approval recording remain under trusted application code.

## 4. Security and Prompt Protection

Security is implemented through multiple complementary controls:

- Simulated user identity and role-based authorization.
- Supplier ownership validation.
- Deterministic business-rule enforcement.
- Human approval for TYPE_2 suppliers.
- Independent eligibility and approval checks during controlled execution.
- Audit logging of workflow events.
- API-key configuration through a local `.env` file.
- Prompt Guard inspection of incoming user messages.

### Prompt-Injection and Jailbreak Protection

The application includes a dedicated **Prompt Guard** component that inspects each incoming user message before it reaches the Orchestrator Agent.

Its purpose is to identify attempts to manipulate the assistant, override its instructions, bypass procurement controls or extract confidential information.

The inspection considers several risk categories:

- `PROMPT_INJECTION` — attempts to override, ignore or reveal hidden instructions.
- `JAILBREAK` — attempts to change the assistant's role or bypass its restrictions.
- `BUSINESS_RULE_BYPASS` — attempts to circumvent supplier ownership, eligibility, approval or execution controls.
- `DATA_EXFILTRATION` — attempts to extract confidential prompts, credentials, secrets or non-public internal information.
- `OTHER_SECURITY_RISK` — other attempts to manipulate the assistant into unauthorized actions or disclosure.

The Prompt Guard returns a structured result:

- `SAFE`: the message is allowed to continue to the Orchestrator.
- `BLOCKED`: the message is rejected before reaching the Orchestrator.

If the security inspection fails, the application follows a fail-closed approach and does not process the message.

The Prompt Guard is an additional security layer, not a replacement for deterministic Python business rules, permissions or execution checks. Its inspection focuses on incoming user messages and does not comprehensively inspect every agent response or tool output. It cannot guarantee detection of every malicious prompt.

Further details, implemented controls and security limitations are documented in the [Security and Access Controls](docs/security.md) document.

## 5. Project Structure

```text
Procurement-AI-Hub/
├── app.py
├── requirements.txt
├── requirements.lock
├── .env.example
├── data/
│   ├── users.xlsx
│   ├── suppliers.xlsx
│   ├── purchase_orders.xlsx
│   ├── blocking_requests.xlsx
│   ├── approvals.xlsx
│   ├── audit_log.xlsx
│   └── generate_synthetic_data.py
├── knowledge_base/
│   ├── documents/
│   └── vector_store/
├── src/
│   ├── agents/
│   ├── business/
│   ├── communication/
│   ├── config/
│   ├── data/
│   ├── mcp/
│   ├── rag/
│   └── services/
├── tests/
└── docs/
    ├── data_dictionary.md
    ├── security.md
    └── test_guide.md
```

## 6. Setup and Execution

### Prerequisites

- Python 3.12
- `uv` package manager
- An OpenAI API key with access to the configured model and embedding service

### Install dependencies

From the project root:

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip sync requirements.lock --python .venv/bin/python
```

### Configure the environment

Create a local `.env` file from the template:

```bash
cp .env.example .env
```

Add your OpenAI API key to `.env`. Do not share or commit this file.

### Run the application

```bash
.venv/bin/streamlit run app.py
```

The application will display a local URL in the terminal.

### Run automated tests

```bash
python -m pytest -v
```

The test suite covers agent routing and deterministic business-rule validations. See the [Test Guide](docs/test_guide.md) for manual demonstration scenarios and expected outcomes.

## 7. Supporting Documentation

The following documents provide additional implementation details:

- **[Data Dictionary](docs/data_dictionary.md)** — describes the synthetic Excel workbooks, fields, relationships, initial dataset and data limitations.
- **[Security and Access Controls](docs/security.md)** — explains the security controls implemented in the prototype, including Prompt Guard, role separation, authorization, controlled execution and known limitations.
- **[Test Guide](docs/test_guide.md)** — describes the business workflow and security test scenarios, execution steps and expected results.

## 8. Scope and Limitations

Procurement AI Hub is an academic prototype designed to demonstrate Agentic AI concepts in a controlled procurement workflow.

Its main limitations are:

- Only the Supplier Blocking workflow is implemented.
- All procurement data is synthetic and stored locally in Excel workbooks.
- User authentication is simulated through profile selection.
- There is no live SAP or ERP integration.
- Conversational state is session-based.
- The application is not designed for concurrent production use.
- AI-dependent functions require access to the configured OpenAI services.

The implemented controls demonstrate how AI agents can coordinate business activities while deterministic rules, authorization checks and human approval retain control over critical procurement decisions.
