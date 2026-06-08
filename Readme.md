# Secure Inbound Webhook & Multi-Level Accounting API Gateway

> **Odoo 16** · Standalone integration module · `partner_webhook_api`

A standalone, high-performance Odoo 16 integration subsystem that exposes an isolated, low-latency webhook gateway endpoint. Built specifically to securely ingest massive transactional matrices from external web architectures (**Laravel**, **Node.js**, **Next.js**), it handles cryptographically advanced signature verification, defensive idempotent ledger states, dynamic partner initialization, and an automated multi-tier cascading affiliate commission distribution engine.

| Focus Area | What It Delivers |
|---|---|
| **Machine-to-Machine Ingestion** | Raw HTTP POST pipeline with JSON payloads from external platforms into Odoo's accounting core |
| **Cryptographic Security** | HMAC-SHA256 over raw byte streams — no plaintext Bearer tokens |
| **Idempotency** | Email and reference-key lookups prevent duplicate partners, affiliates, and ledger rows on webhook retries |
| **Recursive Ledger Automation** | Sponsor-tree traversal with batch-optimized commission record creation across 3 tiers |

---

## Table of Contents

- [Core Architecture Workflow](#core-architecture-workflow)
- [Security & Defense Matrices](#security--defense-matrices)
- [Financial Data Ingestion & Multi-Level Payouts](#financial-data-ingestion--multi-level-payouts)
- [Data Models](#data-models)
- [Commission Matrix](#commission-matrix)
- [Directory Architecture Map](#directory-architecture-map)
- [API Endpoints Reference](#api-endpoints-reference)
- [Installation & Configuration](#installation--configuration)
- [Client Integration Guide](#client-integration-guide)
- [Example Payload & Response](#example-payload--response)
- [Commission Lifecycle](#commission-lifecycle)
- [Design Decisions](#design-decisions)

---

## Core Architecture Workflow

Single unified pipeline — from external POST through cryptographic gate, idempotent upserts, and downstream ledger automation:

```mermaid
sequenceDiagram
    autonumber
    participant Ext as External Web App
    participant Route as Custom API Route Layer
    participant HMAC as HMAC-SHA256 Verifier
    participant Idem as Idempotent Cache Engine
    participant AR as affiliate.referral
    participant RP as res.partner
    participant INV as account.move
    participant CR as commission.record

    Ext->>Route: POST JSON + signed hash header
    Route->>Route: Validate Content-Type and body size (max 50KB)
    Route->>HMAC: Verify raw bytes before JSON decode

    alt Signature invalid or payload rejected
        HMAC-->>Ext: 403 Unauthorized
    else Signature valid
        HMAC->>Idem: Pass validated payload
        Idem->>AR: search reference_key limit 1
        alt Affiliate not found
            Idem->>AR: create affiliate.referral
        else Affiliate exists
            Idem->>AR: update conversion status
        end
        Idem->>RP: search email limit 1
        alt Customer not found
            Idem->>RP: create res.partner
        end
        AR->>INV: create out_invoice and action_post
        INV->>CR: create_multilevel_commissions via get_uplines
        CR-->>Ext: success invoice_id affiliate_id commission_records
    end
```

Every inbound webhook triggers a cohesive transaction block: affiliate resolution, customer upsert, posted invoice, and commission ledger entries — all within Odoo's ORM and database transaction semantics.

---

## Security & Defense Matrices

Standard token schemas (like plaintext Bearer configurations) are highly prone to man-in-the-middle leakage or replay vectors. This module employs a hardened, bank-grade defense matrix:

### 1. Raw Byte HMAC-SHA256 Cryptography

Incoming requests are intercepted as **raw bytes streams** before JSON decoding. Signatures are extracted from:

| Header | Format |
|---|---|
| X-Odoo-Signature | Base64-encoded raw SHA-256 digest |
| X-Hub-Signature-256 | sha256 equals hex digest (GitHub-style) |

The shared secret is stored in Odoo System Parameters under key `aslt.webhook_secret` via model `ir.config_parameter`. Verification uses constant-time `hmac.compare_digest()` to prevent micro-timing attacks.

```python
mac = hmac.new(secret.encode('utf-8'), raw_body, hashlib.sha256)
calc_b64 = base64.b64encode(mac.digest()).decode('utf-8')
hmac.compare_digest(sig_b64, calc_b64)
```

### 2. Buffer Memory Flooding Prevention (DoS Guard)

The gateway runs a byte-length boundary validation at the controller threshold. Any inbound body stream exceeding **50 KB** is dropped before parsing.

### 3. Idempotent Upsert Control

Webhooks can retry across unstable networks. The module uses `.search(..., limit=1)` on unique identifiers:

| Entity | Unique Key | Behavior on Retry |
|---|---|---|
| res.partner | email | Reuses existing customer |
| affiliate.referral | reference_key | Reuses affiliate; updates status |

### 4. Content-Type Enforcement

Only `application/json` payloads are accepted. All other content types are rejected at the gate.

---

## Financial Data Ingestion & Multi-Level Payouts

Once the security gate clears, a multi-model transaction block runs within a single database transaction loop:

### Automatic Partner Upserting

Derives display names from email local-part via `.split('@')[0].title()` and sets `customer_rank: 1`.

### Untaxed Revenue Basis Allocation

The `create_multilevel_commissions` engine reads `invoice.amount_untaxed` instead of trusting external payload amounts.

### Recursive Multi-Tier Walk

`get_uplines` ascends the sponsor chain up to **3 tiers**, writing `commission.record` entries via `@api.model_create_multi`:

```python
def get_uplines(self, max_levels=3):
    result, current = [], self
    for _ in range(max_levels):
        if not current:
            break
        result.append(current)
        current = current.sponsor_id
    return result
```

```python
net_amount = invoice.amount_untaxed
commission_amount = round((net_amount * level_cfg.percentage) / 100.0, 2)
```

---

## Data Models

| Model | Purpose | Key Fields |
|---|---|---|
| affiliate.referral | Affiliate identity and sponsor tree | reference_key, email, sponsor_id, status |
| commission.level | Admin-configurable tier rates | level, percentage, is_active |
| commission.record | Per-invoice payout ledger line | affiliate_id, invoice_id, level_id, amount, status |
| account.move (inherit) | Invoice with affiliate traceability | affiliate_email, affiliate_reference_key, affiliate_referral_id |

**Sponsor tree:**

```
Level 3 (sponsor) ◄── Level 2 (sponsor) ◄── Level 1 (direct affiliate)
        sponsor_id (Many2one)  ──►  child_ids (One2many)
```

---

## Commission Matrix

Pre-seeded via `data/commission_levels_data.xml`:

| Tier | Level | Rate | Description |
|:---:|:---:|:---:|---|
| Tier 1 | 1 | 15.0% | Direct referral — base affiliate |
| Tier 2 | 2 | 5.0% | Sponsor (upline) |
| Tier 3 | 3 | 2.5% | Sponsor's sponsor |

Status flow: `pending` → `approved` → `paid` (or `cancelled`).

---

## Directory Architecture Map

```text
partner_webhook_api/
├── __init__.py
├── __manifest__.py
├── Readme.md
├── controllers/
│   ├── __init__.py
│   └── webhook_controller.py
├── models/
│   ├── __init__.py
│   ├── account_move.py
│   ├── affiliate_referral.py
│   ├── commission_level.py
│   └── commission_record.py
├── data/
│   ├── system_parameters.xml
│   └── commission_levels_data.xml
├── security/
│   └── ir.model.access.csv
└── views/
    ├── affiliate_referral_views.xml
    └── commission_views.xml
```

| Path | Role |
|---|---|
| webhook_controller.py | Cryptographic gate, HTTP routing, payload extraction |
| account_move.py | Affiliate tracking fields on financial ledgers |
| affiliate_referral.py | Upline/downline tree traversal |
| commission_level.py | Multi-tier commission configuration |
| commission_record.py | Batch-calculated ledger accounting lines |
| system_parameters.xml | Webhook secret and URL parameters |
| commission_levels_data.xml | Pre-seeded tier rates (15% / 5% / 2.5%) |
| ir.model.access.csv | ACLs for users and accounting managers |

---

## API Endpoints Reference

### 1. Inbound Transaction Hook

| Property | Value |
|---|---|
| Route | /affiliate/webhook/invoice |
| Method | POST |
| Type | http (raw stream processing) |
| Auth | X-Odoo-Signature or X-Hub-Signature-256 |
| CSRF | Disabled (csrf=False) for M2M |

### 2. Monitoring and Reporting Hooks

| Route | Method | Type | Access |
|---|---|---|---|
| /affiliate/webhook/status | GET | http | Public heartbeat |
| /affiliate/webhook/test | GET, POST | http | Public sandbox debugger |
| /affiliate/api/commissions/{id} | GET | http | Authenticated Odoo session |

> Route `{id}` is the numeric `affiliate.referral` record ID.

---

## Installation & Configuration

### Prerequisites

| Requirement | Detail |
|---|---|
| Odoo version | 16.0 |
| Core dependencies | base, account, web |

### Install Configuration

1. Copy `partner_webhook_api` into your Odoo addons path.
2. Update the apps list: **Apps → Update Apps List**.
3. Search for **Partner Webhook API** and install.
4. Open **Settings → Technical → System Parameters** and configure:

| Parameter Key | Description |
|---|---|
| aslt.webhook_secret | HMAC shared secret (must match external platform) |
| aslt.webhook_url | Outbound reference URL for external callbacks |

5. Verify the gateway is live:

```bash
curl https://your-odoo-instance.com/affiliate/webhook/status
```

> **Tip:** Rotate `aslt.webhook_secret` in production. The default seed value in `data/system_parameters.xml` is for development only.

---

## Client Integration Guide

### Signing a Request (Node.js)

```javascript
const crypto = require('crypto');
const secret = process.env.ODOO_WEBHOOK_SECRET;
const payload = JSON.stringify({
  invoice: {
    partner_email: 'customer@example.com',
    amount: 1000.00,
    currency: 'AED',
    description: 'Service payment',
  },
  affiliate: {
    reference_key: 'JOHN2024',
    email: 'john@example.com',
    name: 'John Doe',
  },
});
const signature = crypto.createHmac('sha256', secret).update(payload).digest('base64');
await fetch('https://your-odoo-instance.com/affiliate/webhook/invoice', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'X-Odoo-Signature': signature },
  body: payload,
});
```

### Signing a Request (PHP / Laravel)

```php
$secret = config('services.odoo.webhook_secret');
$payload = json_encode($data);
$signature = base64_encode(hash_hmac('sha256', $payload, $secret, true));
Http::withHeaders([
    'Content-Type' => 'application/json',
    'X-Odoo-Signature' => $signature,
])->post('https://your-odoo-instance.com/affiliate/webhook/invoice', $data);
```

---

## Example Payload & Response

### Request

```json
{
  "invoice": {
    "partner_email": "customer@example.com",
    "amount": 1000.00,
    "currency": "AED",
    "description": "Service payment"
  },
  "affiliate": {
    "reference_key": "JOHN2024",
    "email": "john@example.com",
    "name": "John Doe"
  }
}
```

### Success Response

```json
{
  "status": "success",
  "invoice_id": 42,
  "affiliate_id": 7,
  "commission_records": [101, 102, 103]
}
```

### Error Response

```json
{
  "status": "error",
  "message": "Unauthorized: invalid signature"
}
```

---

## Commission Lifecycle

```
Webhook received
      │
      ▼
commission.record created (pending)
      │
      ▼
action_approve() ──► approved
      │
      ▼
action_pay() ──► paid (paid_at, paid_by recorded)
```

Administrators manage records via `views/commission_views.xml`. Methods `action_cancel` and `action_reset_to_pending` support operational corrections.

---

## Design Decisions

| Decision | Rationale |
|---|---|
| Raw-byte HMAC before JSON parse | Prevents tampering between signature and payload consumption |
| amount_untaxed as commission basis | Commissions reflect net revenue after discounts |
| get_uplines tree walk | O(depth) traversal with configurable max_levels |
| model_create_multi override | Batch-friendly create path for webhook bursts |
| ir.config_parameter for secrets | No secrets in source; rotatable via admin UI |
| Standalone module extraction | Independently deployable from aslt_ext |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Framework | Odoo 16 ORM |
| HTTP Layer | odoo.http controllers (type=http) |
| Cryptography | Python hmac + hashlib (SHA-256) |
| Accounting | account.move customer invoices |
| Security | ir.config_parameter, ir.model.access.csv |

---

## Author

**Abdul Rafay/Developer**

- Email: [rafaymamduha1@gmail.com]
- Category: Accounting
- Version: `1.0.0`