# Supplier Blocking Procedure

## 1. Purpose

This document describes the Supplier Blocking workflow implemented in Procurement AI Hub.

## 2. Request Submission

1. The Requestor accesses the Streamlit application.
2. The user selects an identity through the simulated login.
3. The Requestor interacts with the Orchestrator through the conversational interface.
4. The Orchestrator identifies the Supplier Blocking intent.
5. The Requestor selects a supplier from the available suppliers they originally created.
6. The Orchestrator displays the selected supplier and requests explicit confirmation.
7. The workflow proceeds only after confirmation.

The authenticated application identity, not information written in chat, determines the Requestor ID and role.

## 3. Supplier Investigation

The Supplier Blocking Agent coordinates the workflow.

When supplier investigation is required, it requests the investigation through the Orchestrator.

The Orchestrator delegates the investigation to the Supplier Status Agent.

The Supplier Status Agent retrieves supplier and purchase order information using authorised read-only tools.

The Supplier Status Agent returns structured findings to the Orchestrator, which passes the findings to the Supplier Blocking Agent.

Specialist agents do not communicate directly with each other.

## 4. Validation Sequence

The blocking validation follows this order:

1. Check whether the supplier exists.
2. Verify that the authenticated Requestor is the original supplier creator.
3. Validate supplier status.
4. Validate supplier type.
5. Retrieve and validate all purchase orders.
6. Determine the appropriate approval route.

The application business rules determine the validation outcome.

If any validation fails, the workflow stops according to the resulting status.

## 5. Validation Outcomes

### DENIED

The business rules prevent blocking.

The Requestor receives an explanation of the reason and the request is closed.

### ALREADY_BLOCKED

The supplier is already blocked.

The Requestor is informed and the request is closed.

### NEEDS_ATTENTION

The request requires Service Team attention because information is missing, invalid, inconsistent or unavailable.

The request is assigned to the Service Team and does not resume automatically.

### ELIGIBLE

All eligibility validations have passed.

The workflow proceeds to the approval route determined by supplier type.

## 6. Approval

### Automatic Approval

For TYPE_1 suppliers, successful validation leads to automatic approval.

### Service Team Approval

For TYPE_2 suppliers, successful validation leads to PENDING_SERVICE_REVIEW.

The Service Team reviews the request through Streamlit and records an approval or rejection.

A rejection must include a reason.

Human approval decisions are recorded by the application, not by an AI agent.

## 7. Controlled Blocking Execution

Sensitive blocking execution is controlled by the application Workflow Service.

Before triggering the action, the Workflow Service independently checks:
- Request authorisation.
- Supplier eligibility.
- Required approval.
- Duplicate execution protection.

The Workflow Service invokes the controlled MCP execution tool only when the required checks pass.

The Supplier Blocking Agent cannot directly invoke the sensitive blocking execution tool.

## 8. User Communication

The Orchestrator is responsible for communicating the final workflow outcome to the user.

Explanations must be clear, accurate and supported by the validation results.

Requestors receive general purchase order summaries without individual PO identifiers or amounts.

The Service Team can access additional technical investigation information when authorised.

## 9. Audit History

The application records relevant workflow events, including:

- Request submission.
- Requestor identity and submission time.
- Validation results and explanations.
- Workflow status changes.
- Service Team assignment.
- Human approval or rejection.
- Approver identity and decision time.
- Blocking execution result.

Audit events are append-only through the application. Corrections must be recorded as new events rather than modifying existing history.

## 10. Roles and Responsibilities

### Requestor

- Initiates Supplier Blocking requests for suppliers they originally created.
- Confirms the selected supplier.
- Receives validation outcomes and explanations.
- Can view their own requests and history.

### Service Team

- Reviews TYPE_2 requests.
- Approves or rejects pending requests.
- Investigates NEEDS_ATTENTION requests.
- Can view all requests and their history.
- Cannot initiate Supplier Blocking requests.

### Orchestrator Agent

- Receives all user messages.
- Identifies and classifies user intent.
- Delegates work to specialist agents.
- Coordinates agent communication.
- Communicates outcomes to users.

### Supplier Status Agent

- Performs read-only supplier and purchase order investigation.
- Returns structured findings and evidence.

### Supplier Blocking Agent

- Coordinates the Supplier Blocking workflow.
- Interprets investigation findings.
- Requests controlled workflow actions through the application.

### Policy and Guidelines Agent

- Answers procurement policy and guideline questions using the knowledge base.
