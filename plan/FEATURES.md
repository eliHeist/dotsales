# TerekaOnline feature plan

**Draft for feature confirmation** · Based on all six photos in this folder and the current TerekaOnline workflows.

## Business priority

Give a business owner a reliable answer to two daily questions. **Where did my stock go, and where is the money for it?** A branch can sell out because goods were sold, transferred, damaged or miscounted. Each explanation calls for a different response. Separately, a sale can leave money outstanding. Linking goods, people and payments lets the owner investigate discrepancies, collect debts and decide what to reorder.

This is especially useful for multi-branch retailers and wholesalers. A phone shop needs to trace individual devices. A business selling dated goods needs to identify batches at risk. Ordinary products should remain quick to sell without either requirement.

## What carries forward

TerekaOnline already supports companies, branches, users and permission groups, product codes and branch assignments, dated stock batches, costs, selling prices, multi-item sales, and multiple payments by cash, mobile money or bank. Keep paid, partially paid and credit sales, sale history, branch stock balances and date-filtered income, debt and profit analysis.

Today, batch availability is received quantity less sold quantity. Debt is attached to individual sales. The main change is to explain other stock movements and connect balances across transactions.

## Feature inventory

The references below use the time portion of each photo filename. **Shown** describes visible controls, **Menu** identifies named areas whose full workflows are unseen, and **Proposed** describes how they could work together.

### 1. Products and pricing · 161526 and 161640

- **Shown** — Extend the product list and form with category, measurement unit, minimum quantity, wholesale price, minimum wholesale price, barcode, active status, expiry tracking and IMEI tracking. Offer all branches or reveal a checklist of selected branches. Keep the current branch visible.
- **Menu** — Manage measurement units, product categories and product groups.
- **Proposed** — Keep the existing product code distinct from its barcode. Use the wholesale price at checkout and require approval below the minimum. Preserve historical sale prices when prices change.

### 2. Stock management · 164501

- **Menu** — Expand current stock levels and stock batches into dedicated lists. Add opening stock, minimum stock, unsold stock, expiring stock, expired stock and stock transfers.
- **Shown** — Separate stock increases and decreases under adjustments. Manage cause types. The increase register shows entry date, branch, product, unit and quantity increased, with Add, filters, Excel export and Print IMEIs.
- **Proposed** — Record opening quantities once. Distinguish purchases from corrections. Explain adjustments with reasons such as damage or count correction. Track transfers from dispatch through receipt, including goods in transit. Record expiry by batch and IMEI by device. Keep expired goods separate from saleable stock.
- **Owner decision** — Use low stock to reorder, unsold stock to consider redistribution, and approaching expiry to prioritize sales or returns.

### 3. Customers, suppliers and purchasing · 164307

- **Shown** — Add and filter suppliers, display name, primary phone and primary email, and export to Excel.
- **Menu** — Customers, customer balances, customer opening balance, suppliers, supplier balances, supplier opening balance and purchase history.
- **Proposed** — Create customer profiles and carry forward existing debts on both sides. Link purchases to supplier, receiving branch, goods, costs and payments. Receiving goods increases stock once. Link later payments to the outstanding balance. Show each party's transactions and remaining balance.

### 4. Checkout and sale history · 165427

- **Shown** — Select branch, sale date and time, receipt number, sale type (Wholesale is visible), salesperson, and named or cash/one-time customer. Show total amount, payment status, amount paid, payment mode, change and a separate payment receipt number.
- **Shown** — Scan a barcode or IMEI, or choose a product manually. Add and remove rows. Show units, available quantity, sold quantity, sale price, line total and IMEI numbers.
- **Proposed** — Retain existing payment options. Offer retail alongside wholesale. Prevent selling the same device twice or selling more than available. Require a named customer for unpaid balances. Find past sales by receipt, customer, salesperson or IMEI.

### 5. Staff, settings and record cleanup · 165317

- **Shown** — Add shift types and list them by name and entry date with sorting, pagination and Excel export.
- **Menu** — Bring user groups, user accounts and branches together under Security Settings. Add system logs, shift days, shift email settings, system settings, Merge Customers and Merge Products.
- **Proposed** — Log who changed stock, prices or payments from the first rollout. Preview duplicate merges and preserve receipts, quantities and balances. Confirm shift email recipients, timing and contents before adding scheduled summaries.

### 6. Navigation, accounts and reporting · across photos

- **Shown** — Group related pages in a collapsible sidebar. Provide a current-branch selector, back navigation, clear page titles, Save and Cancel, and consistent list controls including filters, sorting, page size, record counts, empty results and Excel export where relevant.
- **Menu** — Main Dashboard, Sale History, Purchase History, Accounts Management and Reports. The photos do not reveal the accounts or reports submenus.
- **Proposed** — Start with money received, supplier payments, customer debt and supplier obligations. Show branch and company totals with links to underlying records. Separate sales value from money collected during the same period. Show stock exceptions and gross profit. Expenses, payroll and full accounting remain outside this draft pending confirmation.

## Suggested rollout

| Stage | Business outcome | Demonstration before moving on |
| --- | --- | --- |
| 1. Catalog and access | Staff see the right goods at the right branch. | Assign a product to two branches, set prices and tracking rules, and verify visibility and logged changes. |
| 2. Opening position and purchasing | Owners know what they started with and what they owe. | Reconcile existing batches and unpaid sales before adding opening figures. Receive a partly paid purchase and check stock and supplier balance. |
| 3. Stock control | Managers can explain changes outside sales. | Transfer stock, correct a damaged unit and review low, unsold and expiring items. |
| 4. Checkout and collections | Each sale links goods to a seller, receipt and payment. | Scan a device, sell on partial credit, collect the remainder and retrieve the original receipt. |
| 5. Oversight | Owners can review daily activity and resolve discrepancies. | Compare branch totals, review logs and shifts, merge duplicates and export supporting records. |

## Example for feature confirmation

A shop receives 10 phones at UGX 400,000 each and pays the supplier UGX 3,000,000. It transfers three to a second branch. That branch sells one for UGX 500,000 and collects UGX 300,000.

After receipt of the transfer, the first branch holds **7**, the second **2**, and the company **9**. The business owes the supplier **UGX 1,000,000**. The customer owes **UGX 200,000**. Gross profit on the sale is **UGX 100,000**. Collecting the remainder clears the debt without creating another sale. The owner can trace the sold IMEI from purchase to receipt.

## Decisions still open

1. Should retail and wholesale both be available, and who may authorize a price below the minimum?
2. Should branches share customer and supplier balances, or settle them independently?
3. How long without a sale counts as unsold, and how early should expiry warnings appear?
4. Should transfers require receiving staff confirmation? Should expired items always be blocked at checkout?
5. Do shifts need cash reconciliation, or just scheduling and email summaries?
6. Which accounts and reports are essential beyond the proposed dashboard and balances?
