# Data Dictionary — Procurement AI Hub

## 1. Purpose

This document describes the synthetic Excel data used by the Supplier Blocking workflow in Procurement AI Hub.

The prototype stores business data in separate workbooks under the project's `data/` directory. The workbooks are supplied as pre-generated synthetic data and are used for demonstration and testing. They are not connected to a live ERP system.

The professor can use the supplied Excel files directly without executing the synthetic data generator.

## 2. Data files

| Workbook | Description |
|---|---|
| `users.xlsx` | Application users, roles and active status |
| `suppliers.xlsx` | Supplier master records and original creator |
| `purchase_orders.xlsx` | Purchase-order amounts and invoicing progress |
| `blocking_requests.xlsx` | Supplier blocking requests and current workflow status |
| `approvals.xlsx` | Automatic and human approval decisions |
| `audit_log.xlsx` | Append-only workflow audit events |

The initial Excel workbooks are included in the project repository. The application reads and updates these files during execution.

## 3. Field definitions

### 3.1 `users.xlsx`

| Field | Description |
|---|---|
| `user_id` | Unique identifier for an application user |
| `display_name` | Name displayed in the application |
| `role` | Application role: Requestor or Service Team |
| `is_active` | Indicates whether the user can log in |

**Role values**

- `REQUESTOR`
- `SERVICE_TEAM`

The application normalizes these values for display and permission checks.

### 3.2 `suppliers.xlsx`

| Field | Description |
|---|---|
| `supplier_id` | Unique identifier for a supplier |
| `supplier_name` | Supplier's display name |
| `country` | Supplier country |
| `supplier_type` | Supplier category used to determine the approval route |
| `status` | Current supplier status |
| `created_by` | User ID of the Requestor who originally created the supplier |
| `created_at` | Supplier creation timestamp |

**Supplier type values**

- `TYPE_1` — eligible requests use the automatic approval route after all validations pass.
- `TYPE_2` — eligible requests require Service Team approval.

**Supplier status values used by the workflow**

- `ACTIVE`
- `INACTIVE`
- `BLOCKED`

The `created_by` field is the source of truth for supplier ownership in the blocking workflow.

### 3.3 `purchase_orders.xlsx`

| Field | Description |
|---|---|
| `po_id` | Unique identifier for a purchase order |
| `supplier_id` | Supplier associated with the purchase order |
| `total_amount` | Total purchase-order amount |
| `invoiced_amount` | Amount invoiced against the purchase order |

The workflow considers a purchase order fully invoiced when:

`invoiced_amount == total_amount`

The outstanding amount is calculated by the application:

`outstanding_amount = total_amount - invoiced_amount`

`outstanding_amount` is a calculated value; it is not a stored column in the workbook.

### 3.4 `blocking_requests.xlsx`

| Field | Description |
|---|---|
| `request_id` | Unique identifier for a supplier blocking request |
| `supplier_id` | Supplier targeted by the request |
| `requestor_id` | User ID of the Requestor who submitted the request |
| `submitted_at` | Request submission timestamp |
| `status` | Current workflow status |
| `updated_at` | Timestamp of the latest request update |

**Request status values**

| Status | Meaning |
|---|---|
| `RECEIVED` | Request received |
| `VALIDATING` | Eligibility validation in progress |
| `ALREADY_BLOCKED` | Supplier was already blocked |
| `DENIED` | Request denied by a business rule |
| `NEEDS_ATTENTION` | Required information is missing, invalid, inconsistent or unavailable |
| `PENDING_SERVICE_REVIEW` | TYPE_2 request awaiting Service Team decision |
| `AUTO_APPROVED` | TYPE_1 automatic approval recorded |
| `COMPLETED` | Supplier blocking execution completed |
| `REJECTED` | Service Team rejected the request |

### 3.5 `approvals.xlsx`

| Field | Description |
|---|---|
| `approval_id` | Unique identifier for an approval record |
| `request_id` | Blocking request associated with the approval |
| `approver_id` | User ID of the approver, or `SYSTEM` for automatic approval |
| `decision` | Approval decision |
| `decision_at` | Timestamp when the decision was recorded |
| `rejection_reason` | Mandatory explanation for a rejection; otherwise empty |

**Decision values used by the workflow**

- `AUTO_APPROVED` — automatic TYPE_1 approval recorded by the system.
- `APPROVED` — human TYPE_2 approval by a Service Team member.
- `REJECTED` — human TYPE_2 rejection by a Service Team member.

### 3.6 `audit_log.xlsx`

| Field | Description |
|---|---|
| `event_id` | Unique identifier for an audit event |
| `request_id` | Blocking request associated with the event |
| `event_type` | Name of the event being recorded |
| `actor_id` | User ID or system identity responsible for the event |
| `event_at` | Event timestamp |
| `previous_status` | Request status before the event, when applicable |
| `new_status` | Request status after the event, when applicable |
| `details` | Additional event information |

Examples of event types include:

- `REQUEST_SUBMITTED`
- `VALIDATION_PASSED`
- `SERVICE_TEAM_APPROVED`
- `SERVICE_TEAM_REJECTED`
- `SUPPLIER_BLOCKED`

Audit events are appended by the application; existing audit records are not updated through the Excel writer.

## 4. Relationships between workbooks

The relationships use identifiers rather than duplicated descriptive information:

- `suppliers.created_by` references `users.user_id`.
- `blocking_requests.requestor_id` references `users.user_id`.
- `purchase_orders.supplier_id` references `suppliers.supplier_id`.
- `blocking_requests.supplier_id` references `suppliers.supplier_id`.
- `approvals.request_id` references `blocking_requests.request_id`.
- `audit_log.request_id` references `blocking_requests.request_id`.
- A human `approvals.approver_id` references `users.user_id`; automatic approvals use `SYSTEM`.

## 5. Data integrity and access

The application data-access layer applies basic integrity checks:

- Excel readers verify that workbook headers match the expected columns.
- Writers validate fields and unique identifiers when appending or updating records.
- Audit-log records are append-only through the application writer.
- Business rules validate supplier ownership, supplier status, purchase-order values, approval requirements and request state before execution.

## 6. Synthetic dataset

The initial synthetic dataset was generated for academic testing and is supplied with the project.

It contains:

| Data | Initial record count |
|---|---:|
| Users | 7 |
| Suppliers | 50 |
| Purchase orders | 100 |
| Blocking requests | 0 |
| Approvals | 0 |
| Audit events | 0 |

The initial user set contains five Requestors and two Service Team members. The supplier set contains both `TYPE_1` and `TYPE_2` suppliers and a mix of `ACTIVE`, `INACTIVE` and `BLOCKED` statuses.

The `generate_synthetic_data.py` script is included in the project to allow the initial synthetic dataset to be regenerated if required. It is not necessary to execute this script to run the application using the supplied workbooks.

### Data changes during application execution

The initial record counts describe the generated dataset before workflow execution.

As the application is used:

- New blocking requests are added to `blocking_requests.xlsx`.
- Automatic and human approval decisions are recorded in `approvals.xlsx`.
- Workflow events are appended to `audit_log.xlsx`.
- Supplier statuses can change from `ACTIVE` to `BLOCKED` after successful execution.

Consequently, the record counts and supplier statuses may differ from the initial dataset after demonstrations or tests.

