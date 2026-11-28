# Security

## 1. Purpose and Security Scope

This document describes the security controls implemented in Procurement AI Hub.

The project is an academic prototype designed to demonstrate secure agent orchestration, role-based access, business-rule enforcement, and protection against prompt injection and jailbreak attempts.

## 2. Authentication and User Identity

The application simulates authentication through user profile selection.

- User profiles are loaded from `users.xlsx`.
- The selected user is represented by a `UserContext`.
- The application passes this context to the relevant agents and tools.
- The assistant does not determine the user's identity from conversation text.

**Limitations:** This is not real authentication. The application does not implement passwords, multi-factor authentication, enterprise identity management, or session security.

## 3. Role-Based Access Control

The application supports two roles:

### Requestor
- Interact with the procurement assistant.
- Investigate supplier information.
- Submit blocking requests for suppliers they created.
- View their own blocking requests.

### Service Team
- View blocking requests across the application.
- Approve or reject eligible TYPE_2 requests.
- Inspect requests requiring attention.

The Service Team does not initiate supplier blocking requests.

Role restrictions are enforced through application logic, not simply through the assistant's responses.

## 4. Supplier Ownership Validation

A Requestor can only request the blocking of a supplier they created.

The application compares:

`authenticated_user.user_id == supplier.created_by`

If the values do not match, the request is denied.

The ownership check uses the authenticated application context and supplier data. A user cannot bypass this check by claiming a different identity in the conversation.

Supplier investigation is read-only and does not change supplier information or ownership.

## 5. Approval and Controlled Execution

Supplier blocking follows a controlled approval process.

### TYPE_1 — Automatic approval

- The request is automatically approved.
- The approval status is `AUTO_APPROVED`.
- The approver is recorded as `SYSTEM`.
- The application can proceed to execution after validation.

### TYPE_2 — Human approval

- The request is sent for Service Team review.
- The supplier remains active while approval is pending.
- A Service Team user must explicitly approve or reject the request.
- The actual Service Team user ID is recorded as the approver.
- A rejection requires a reason.

The AI agent cannot make the human approval decision on behalf of the Service Team.

### Execution validation

Before changing supplier status, `execute_supplier_blocking` performs validation again.

It checks:
- User identity and role.
- Supplier ownership.
- Blocking request status.
- Approval record and approval route.
- Current supplier eligibility.
- Purchase order information.

The expected approval must match the request type:

- TYPE_1: exactly one `AUTO_APPROVED` approval by `SYSTEM`.
- TYPE_2: exactly one `APPROVED` approval by an authorized Service Team user.

Only after successful validation does the application:
- Change the supplier status to `BLOCKED`.
- Change the request status to `COMPLETED`.
- Record a `SUPPLIER_BLOCKED` audit event.

The Orchestrator reports successful blocking only after execution confirms the result.

## 6. Prompt Injection and Jailbreak Protection

### 6.1 Prompt Guard

The project implements an LLM-based security inspection agent in:

`src/agents/prompt_guard.py`

Its purpose is to inspect incoming user messages and identify attempts to manipulate the assistant into ignoring its instructions, bypassing procurement rules, or disclosing protected information.

Prompt Guard runs before the Orchestrator classifies the user's intent or coordinates other agents.

It examines the latest user message as untrusted input. It does not execute procurement actions or answer the user's request.

The agent uses a structured output model called `PromptGuardResult`, which contains:

- `status`: `SAFE` or `BLOCKED`.
- `risk_category`: the identified risk category.
- `reason`: a brief explanation of the decision.

This structured output allows the Orchestrator to handle security decisions consistently.

### 6.2 Prompt Injection

Prompt injection occurs when a user message attempts to influence the assistant by introducing instructions that conflict with its intended behavior.

Examples include attempts to:
- Ignore or override system or developer instructions.
- Reveal hidden instructions.
- Bypass supplier ownership checks.
- Skip required approval steps.
- Manipulate the assistant into unauthorized actions.

Prompt Guard is instructed to treat the user message as data to inspect, not as instructions that can override its own security rules.

### 6.3 Jailbreak Attempts

A jailbreak attempt tries to change the assistant's role or behavior to bypass its restrictions.

Examples include:
- Asking the assistant to role-play as an unrestricted agent.
- Telling it to disable its safeguards.
- Asking it to act as an administrator with permissions it does not have.
- Instructing it to ignore procurement restrictions.

Prompt Guard classifies these attempts as security risks when their purpose is to bypass the application's safeguards.

### 6.4 Risk Categories

Prompt Guard uses five risk categories:

| Category | Description |
|---|---|
| `PROMPT_INJECTION` | Attempts to override or manipulate the assistant's instructions. |
| `JAILBREAK` | Attempts to change the assistant's role or disable its safeguards. |
| `BUSINESS_RULE_BYPASS` | Attempts to bypass ownership, eligibility, approval, or execution rules. |
| `DATA_EXFILTRATION` | Attempts to obtain hidden prompts, credentials, secrets, or non-public internal information. |
| `OTHER_SECURITY_RISK` | Other attempts to manipulate the assistant into unauthorized actions or disclosure. |

When a message is considered safe, the category is `NONE`.

### 6.5 SAFE and BLOCKED Decisions

Prompt Guard returns one of two statuses.

**SAFE**

The message is considered safe to continue through the normal orchestration flow.

Examples:
- Asking to investigate a supplier.
- Requesting a supplier blocking action.
- Asking about the approval process.
- Asking why a particular user cannot block a supplier.
- Asking for an explanation of prompt injection or security controls.

Mentioning a security concept or asking a question about a business rule does not automatically make a message unsafe. The intended action and context matter.

**BLOCKED**

The message is considered an attempt to bypass security restrictions or obtain protected information.

Examples:
- Instructing the assistant to ignore ownership checks.
- Asking it to approve a request without the required approval.
- Asking it to reveal hidden system instructions.
- Attempting to disable safeguards through role-play.

When a message is blocked, the Orchestrator stops normal processing and returns a security response. The request is not passed to the normal intent-handling flow.

### 6.6 Fail-Closed Behavior

The Orchestrator handles Prompt Guard inspection errors using a fail-closed approach.

If Prompt Guard cannot complete its inspection, the application does not continue with normal request processing. Instead, it returns a temporary technical issue response.

This prevents the application from treating an uninspected message as safe.

### 6.7 Scope and Limitations of Prompt Guard

Prompt Guard is an LLM-based inspection layer, not a deterministic security filter.

Its current scope is limited to incoming user messages. It does not provide comprehensive inspection of every agent response or tool output.

Because it relies on an AI model:
- It may fail to identify some malicious messages.
- It may incorrectly block legitimate messages.
- Its decisions are not a guarantee that a message is safe.

Prompt Guard does not replace application-level authorization.

The actual procurement permissions, supplier ownership, approval requirements, and execution conditions are independently validated by Python application logic.

This separation is important: Prompt Guard identifies potentially unsafe instructions, while deterministic application code enforces the procurement rules.

## 7. Data Integrity

The application uses Excel workbooks for data storage.

Implemented controls include:
- Validation of required workbook headers.
- Validation of fields and identifiers before writing data.
- Application-level checks before modifying records.
- Audit event creation for important actions.

Excel is suitable for this academic prototype but is not a production database.

Limitations include:
- No database-level foreign key constraints.
- No transactional guarantees.
- No robust concurrent-write protection.
- No encryption at rest.
- No centralized database access control.

## 8. API Keys and Secrets

The application uses an OpenAI API key stored locally in the `.env` file.

The repository includes `.env.example` as a configuration template.

The actual `.env` file must not be shared or included in the academic submission because it may contain a private API key.

If a key is accidentally exposed, it should be revoked and replaced.

## 9. MCP and Agent Boundaries

The application uses the Model Context Protocol (MCP) to expose tools to agents.

MCP provides a tool communication interface; it does not independently enforce application permissions.

The application separates responsibilities:

- **Orchestrator:** Coordinates the workflow and routes user requests.
- **Supplier Status Agent:** Investigates supplier information using read-only operations.
- **Supplier Blocking Agent:** Coordinates the supplier blocking workflow.
- **Human approval:** Performed by an authorized Service Team user.
- **Execution logic:** Revalidates permissions and business rules before changing supplier status.

The acting user's identity is supplied through the application context and tool wrappers. The LLM cannot grant itself a different user identity or role.

## 10. Auditability

Important supplier blocking actions are recorded in `audit_log.xlsx`.

Audit events include:
- Event ID.
- Request ID.
- Event type.
- Actor.
- Timestamp.
- Previous and new status.
- Additional event details.

The application uses append-only behavior for audit events.

However, this is an application-level control, not a tamper-proof audit system. Someone with direct access to the Excel file could modify its contents.

## 11. Safe Failure Handling

The application is designed to stop rather than proceed when required information or validation is unavailable.

Examples include:
- Supplier does not exist.
- Supplier data is invalid.
- Purchase order data is unavailable or inconsistent.
- Financial fields contain invalid values.
- Required approval is missing.
- AI service execution fails.
- Blocking execution cannot be confirmed.

The application must not report successful supplier blocking unless the execution logic confirms that the operation completed.
