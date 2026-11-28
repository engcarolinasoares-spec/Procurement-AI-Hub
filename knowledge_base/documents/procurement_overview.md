# Procurement Overview

## 1. Procurement and Supplier Lifecycle Management

Procurement is the business function responsible for managing the acquisition of goods and services from external suppliers.

Supplier Lifecycle Management covers the management of suppliers throughout their relationship with an organisation. It includes supplier information, supplier status, contractual information, purchase orders, compliance and supplier-related administrative processes.

## 2. Procurement AI Hub

Procurement AI Hub is an academic Multi-Agent Procurement Management Platform focused on Supplier Lifecycle Management.

The platform demonstrates how Agentic AI, Retrieval-Augmented Generation (RAG), Model Context Protocol (MCP) and human approval can support procurement activities.

The platform uses synthetic supplier and purchasing data stored in Excel workbooks. It does not connect to a real SAP or ERP system.

## 3. Supplier Blocking

Supplier Blocking is the only business workflow implemented in this project.

The workflow evaluates whether a supplier is eligible for blocking based on supplier ownership, supplier status, supplier type and purchase order information.

Depending on the supplier type and validation results, the request may follow an automatic approval route or require human approval from the Service Team.

## 4. Platform Agents

The platform contains four agents:

### 4.1 Orchestrator Agent

The Orchestrator is the Front Door Agent and the only conversational entry point.

It identifies user intent, classifies requests, delegates tasks to specialist agents, coordinates their responses and communicates the final answer to the user.

### 4.2 Policy and Guidelines Agent

The Policy and Guidelines Agent answers questions about procurement concepts, policies and Supplier Blocking guidelines.

It uses Retrieval-Augmented Generation to retrieve relevant information from the procurement knowledge base.

### 4.3 Supplier Status Agent

The Supplier Status Agent investigates supplier master data and purchase order information.

It is a read-only specialist and returns structured investigation findings to the Orchestrator.

### 4.4 Supplier Blocking Agent

The Supplier Blocking Agent coordinates the Supplier Blocking workflow.

It requests supplier investigations through the Orchestrator, interprets validation results and coordinates the next workflow step.

It cannot independently approve requests or directly execute sensitive blocking actions.

## 5. Human Oversight

Human approval is required for TYPE_2 suppliers.

The Service Team reviews pending requests through the application and records an approval or rejection.

AI agents cannot make human approval decisions.

## 6. Project Limitations

Procurement AI Hub is an academic prototype.

It uses synthetic data, simulated user identities and local Excel workbooks. It is not a production procurement system and does not provide real ERP integration or enterprise-grade authentication.
