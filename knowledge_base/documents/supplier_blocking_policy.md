# Supplier Blocking Policy

## 1. Purpose

This document describes the Supplier Blocking eligibility and approval rules implemented in Procurement AI Hub.

These rules are specific to the academic prototype and should not be interpreted as an external organisation's official procurement policy.

## 2. Supplier Ownership

Only the original creator of a supplier can initiate a Supplier Blocking request for that supplier.

The original creator is identified by the immutable created_by field in the supplier master record.

The authenticated Requestor ID must match the supplier's original created_by value.

If the supplier does not exist or the Requestor is not its original creator, the request is DENIED and closed.

## 3. Supplier Status

The supplier status determines whether the workflow can continue.

### ACTIVE

The supplier passes the status validation and the workflow continues.

### BLOCKED

The supplier is already blocked.

The outcome is ALREADY_BLOCKED and the request is closed.

### INACTIVE

The supplier cannot proceed through the normal blocking workflow.

The outcome is NEEDS_ATTENTION and the request is assigned to the Service Team.

### Missing or Invalid Status

A missing, blank or unsupported status also produces NEEDS_ATTENTION.

The Service Team must be informed that the supplier status requires attention.

## 4. Supplier Type

The platform recognises two supplier types.

### TYPE_1

TYPE_1 suppliers do not have a valid contract.

When all eligibility checks pass, the request follows the automatic approval route.

### TYPE_2

TYPE_2 suppliers have a valid contract.

When all eligibility checks pass, the request must be reviewed by the Service Team.

### Missing or Invalid Supplier Type

A missing or unsupported supplier type produces NEEDS_ATTENTION.

## 5. Purchase Order Validation

All purchase orders associated with the supplier must be fully invoiced before blocking can proceed.

A purchase order is considered completed only when its total amount has been fully invoiced.

Goods receipt and delivery status are not used to determine whether a purchase order is completed.

The outstanding balance is calculated as:

Outstanding Balance = Total Amount - Invoiced Amount

### No Purchase Orders

If the supplier has no purchase orders and the query completed successfully, the purchase order validation passes.

### All Purchase Orders Completed

If every purchase order is fully invoiced, the purchase order validation passes.

### Outstanding Purchase Orders

If at least one purchase order has an outstanding balance, the blocking request is DENIED.

A new request may be submitted later once all purchase orders are fully invoiced, subject to complete revalidation.

### Unavailable Purchase Order Information

If purchase order information cannot be retrieved, the outcome is NEEDS_ATTENTION.

The request must not proceed to approval or execution.

### Inconsistent Purchase Order Information

Missing, invalid or inconsistent purchase order data produces NEEDS_ATTENTION.

Examples include:
- A purchase order belonging to a different supplier.
- Missing purchase order amounts.
- Non-numeric or negative amounts.
- Invoiced amount greater than total amount.

## 6. Approval Requirements

Approval takes place only after all eligibility validations have passed.

### TYPE_1

TYPE_1 requests follow automatic approval.

### TYPE_2

TYPE_2 requests are submitted to the Service Team for human approval.

The Service Team can approve or reject the request.

A rejection reason is mandatory. An approval comment is optional.

AI agents cannot approve or reject requests.

## 7. Validation Outcomes

The platform uses the following outcomes:

- ELIGIBLE: All eligibility validations passed.
- DENIED: A business rule prevents blocking.
- NEEDS_ATTENTION: Information is missing, invalid, inconsistent or unavailable.
- ALREADY_BLOCKED: The supplier is already blocked.

Each outcome must include a clear explanation suitable for communication to the Requestor.

## 8. Sensitive Purchase Order Information

Purchase order identifiers and individual purchase order amounts are sensitive information.

Requestors must receive aggregate purchase order summaries only.

Requestor-facing summaries may include:
- Total number of purchase orders.
- Number of completed purchase orders.
- Number of incomplete purchase orders.

Individual purchase order identifiers and amounts must not be included in Requestor-facing responses.

Authorised Service Team users may access individual purchase order details for investigation.

Sensitive information must be restricted through application-level access controls rather than relying only on AI agent instructions.
