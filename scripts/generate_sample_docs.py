"""Generate synthetic sample PDFs for every IntelliDocs target domain.

Run from the repo root:
    .venv\\Scripts\\python.exe scripts\\generate_sample_docs.py

Outputs go to ./sample-docs/<domain>/. All content is fictional.
"""

from __future__ import annotations

from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sample-docs"

INVOICE_SCHEMA = """{
  "type": "object",
  "properties": {
    "document_type": {"type": "string"},
    "invoice_number": {"type": "string"},
    "vendor": {"type": "string"},
    "invoice_date": {"type": "string"},
    "total_amount": {"type": "number"},
    "currency": {"type": "string"}
  },
  "required": ["document_type", "invoice_number", "vendor", "total_amount"]
}"""


def write_pdf(path: Path, title: str, pages: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for index, paragraphs in enumerate(pages):
        page = doc.new_page(width=595, height=842)
        heading = title if index == 0 else f"{title} (continued - page {index + 1})"
        text = heading + "\n\n" + "\n\n".join(paragraphs)
        page.insert_textbox(fitz.Rect(56, 50, 539, 792), text, fontsize=10, fontname="helv")
    doc.save(str(path))
    doc.close()


def write_scanned(path: Path, title: str, lines: list[str]) -> None:
    """Render text to an image and embed it, so the PDF has no text layer."""
    path.parent.mkdir(parents=True, exist_ok=True)
    source = fitz.open()
    page = source.new_page(width=900, height=500)
    page.insert_textbox(
        fitz.Rect(40, 40, 860, 460),
        title + "\n\n" + "\n".join(lines),
        fontsize=20,
        fontname="hebo",
    )
    pixmap = page.get_pixmap(dpi=150)
    image_bytes = pixmap.tobytes("png")
    source.close()

    output = fitz.open()
    scan_page = output.new_page(width=595, height=842)
    scan_page.insert_image(fitz.Rect(30, 60, 565, 360), stream=image_bytes)
    output.save(str(path))
    output.close()


def generate_ca_finance() -> None:
    base = OUT / "ca-finance"

    write_pdf(
        base / "Balance_Sheet_Acme_2025.pdf",
        "ACME ADVISORY PRIVATE LIMITED - Audited Financial Statements FY 2024-25",
        [
            [
                "1. Independent Auditor's Report",
                "We have audited the financial statements of Acme Advisory Private Limited for the "
                "year ended 31 March 2025. In our opinion the statements give a true and fair view "
                "in accordance with the Companies Act, 2013. Auditor: M/s Rao & Associates, "
                "Chartered Accountants.",
                "2. Statement of Profit and Loss (FY 2024-25)",
                "Revenue from operations: Rs. 4.20 crore, compared with Rs. 3.80 crore in the "
                "previous year FY 2023-24, an increase of 10.5 percent. Growth was driven by higher "
                "advisory retainers and statutory audit fees.",
                "Employee benefit expense: Rs. 2.35 crore. EBITDA: Rs. 1.12 crore. "
                "Profit after tax: Rs. 62 lakh (previous year Rs. 48 lakh).",
            ],
            [
                "3. Balance Sheet as at 31 March 2025",
                "Trade receivables: Rs. 1.05 crore. Cash and bank balances: Rs. 48 lakh. "
                "Trade payables: Rs. 34 lakh (previous year Rs. 35 lakh), a decrease of about "
                "three percent. Current ratio: 1.8 times.",
                "No long-term borrowings are outstanding as at 31 March 2025. The firm has no "
                "secured loans or debentures.",
            ],
            [
                "4. Notes to Accounts",
                "GST compliance: all monthly GSTR-3B returns for FY 2024-25 were filed on time. "
                "TDS was deducted and deposited under Sections 194J and 194C. Statutory dues "
                "outstanding at year end: nil.",
                "Fixed assets: office equipment and computers with a written down value of "
                "Rs. 18 lakh. No asset was revalued during the year.",
            ],
        ],
    )

    write_pdf(
        base / "Balance_Sheet_Acme_2024.pdf",
        "ACME ADVISORY PRIVATE LIMITED - Audited Financial Statements FY 2023-24",
        [
            [
                "1. Independent Auditor's Report",
                "We have audited the financial statements of Acme Advisory Private Limited for the "
                "year ended 31 March 2024. Auditor: M/s Rao & Associates, Chartered Accountants.",
                "2. Statement of Profit and Loss (FY 2023-24)",
                "Revenue from operations: Rs. 3.80 crore, compared with Rs. 3.45 crore in FY 2022-23, "
                "an increase of 10.1 percent.",
                "Employee benefit expense: Rs. 2.10 crore. EBITDA: Rs. 96 lakh. "
                "Profit after tax: Rs. 48 lakh.",
            ],
            [
                "3. Balance Sheet as at 31 March 2024",
                "Trade receivables: Rs. 92 lakh. Cash and bank balances: Rs. 41 lakh. "
                "Trade payables: Rs. 35 lakh (previous year Rs. 33 lakh). Current ratio: 1.7 times.",
                "Long-term borrowings: nil.",
            ],
            [
                "4. Notes to Accounts",
                "GST returns for FY 2023-24 were filed regularly. No statutory dues were outstanding "
                "at 31 March 2024.",
            ],
        ],
    )

    write_pdf(
        base / "Invoice_Acme_INV-2025-0142.pdf",
        "TAX INVOICE",
        [
            [
                "Document type: Tax Invoice",
                "Invoice number: INV-2025-0142",
                "Vendor: Acme Advisory Pvt Ltd, GSTIN 27AABCU9603R1ZM",
                "Billed to: Beta Industries Ltd, Pune",
                "Invoice date: 31 March 2025",
                "Due date: 15 April 2025",
                "Currency: INR",
                "",
                "Line items:",
                "1. Statutory audit fee - FY 2024-25: Rs. 100,000",
                "2. Advisory retainer - Q4 FY 2024-25: Rs. 20,000",
                "Subtotal: Rs. 120,000",
                "GST @ 18 percent: Rs. 21,600",
                "Total amount: Rs. 141,600",
            ],
        ],
    )

    write_pdf(
        base / "Invoice_Beta_INV-2025-0187.pdf",
        "TAX INVOICE",
        [
            [
                "Document type: Tax Invoice",
                "Invoice number: INV-2025-0187",
                "Vendor: Beta Associates, GSTIN 27AAECB1234F1Z5",
                "Billed to: Acme Advisory Pvt Ltd, Mumbai",
                "Invoice date: 15 April 2025",
                "Currency: INR",
                "",
                "Line items:",
                "1. Legal review of employment contracts: Rs. 50,000",
                "GST @ 18 percent: Rs. 9,000",
                "Total amount: Rs. 59,000",
            ],
        ],
    )

    write_pdf(
        base / "GSTR-3B_Acme_March_2025.pdf",
        "GST RETURN GSTR-3B - March 2025 - Acme Advisory Pvt Ltd - GSTIN 27AABCU9603R1ZM",
        [
            [
                "3.1 Details of outward supplies and inward supplies liable to reverse charge",
                "Outward taxable supplies (other than zero rated, nil rated and exempted): "
                "Rs. 18,50,000. Integrated tax: nil. Central tax: Rs. 1,66,500. State tax: Rs. 1,66,500.",
                "4. Eligible input tax credit: Integrated tax nil, Central tax Rs. 55,000, "
                "State tax Rs. 55,000. Total ITC: Rs. 1,10,000.",
                "6.1 Payment of tax: net Central tax payable Rs. 1,11,500, net State tax payable "
                "Rs. 1,11,500. Total tax paid: Rs. 2,23,000. Filing date: 18 April 2025.",
            ],
        ],
    )

    write_pdf(
        base / "Bank_Statement_Acme_Feb_2025.pdf",
        "BANK STATEMENT - Acme Advisory Pvt Ltd - HDFC Bank Current Account - February 2025",
        [
            [
                "Account number: XXXXXX4512. Branch: Mumbai Fort. Currency: INR.",
                "Opening balance 1 February 2025: Rs. 12,40,000.",
                "Credits during the month: Rs. 5,20,000 (client receipts).",
                "Debits during the month: Rs. 3,80,000 (salaries, rent, GST and vendor payments).",
                "Closing balance 28 February 2025: Rs. 13,80,000.",
                "Key transactions: 05 Feb - client receipt Rs. 2,10,000; 12 Feb - salary payout "
                "Rs. 1,95,000; 20 Feb - GST payment Rs. 1,02,000; 26 Feb - vendor payment Rs. 59,000.",
            ],
        ],
    )


def generate_legal() -> None:
    base = OUT / "legal"

    write_pdf(
        base / "NDA_Acme_Beta_v1.pdf",
        "MUTUAL NON-DISCLOSURE AGREEMENT - Acme Advisory Pvt Ltd and Beta Industries Ltd - Version 1",
        [
            [
                "This Agreement is made between Acme Advisory Pvt Ltd, Mumbai (the Disclosing Party) "
                "and Beta Industries Ltd, Pune (the Receiving Party), effective 1 April 2024.",
                "1. Confidential Information: all financial, technical and client information shared "
                "between the parties for the purpose of advisory services.",
                "2. Obligations: the Receiving Party shall keep information confidential and use it "
                "only for the agreed purpose.",
                "3. Term: confidentiality obligations continue for 2 years from the effective date.",
                "4. Governing law and jurisdiction: laws of India; courts at Mumbai have exclusive "
                "jurisdiction.",
                "5. Notice: either party may terminate this Agreement with 30 days written notice.",
            ],
        ],
    )

    write_pdf(
        base / "NDA_Acme_Beta_v2.pdf",
        "MUTUAL NON-DISCLOSURE AGREEMENT - Acme Advisory Pvt Ltd and Beta Industries Ltd - Version 2",
        [
            [
                "This Agreement is made between Acme Advisory Pvt Ltd, Mumbai (the Disclosing Party) "
                "and Beta Industries Ltd, Pune (the Receiving Party), effective 1 April 2025.",
                "1. Confidential Information: all financial, technical and client information shared "
                "between the parties for the purpose of advisory services.",
                "2. Obligations: the Receiving Party shall keep information confidential and use it "
                "only for the agreed purpose.",
                "3. Term: confidentiality obligations continue for 3 years from the effective date.",
                "4. Governing law and jurisdiction: laws of India; courts at Pune have exclusive "
                "jurisdiction.",
                "5. Notice: either party may terminate this Agreement with 60 days written notice.",
                "6. Non-solicitation: the Receiving Party shall not solicit employees of the "
                "Disclosing Party during the term and for 12 months thereafter.",
            ],
        ],
    )

    write_pdf(
        base / "Service_Agreement_Acme_Beta.pdf",
        "SERVICE AGREEMENT - Acme Advisory Pvt Ltd (Service Provider) and Beta Industries Ltd (Client)",
        [
            [
                "1. Scope of Services: statutory audit support, tax advisory and monthly management "
                "reporting for Beta Industries Ltd.",
                "2. Fees: Rs. 50,000 per month plus applicable GST, payable within 15 days of invoice.",
                "3. Term: 12 months from 1 May 2025, renewable by mutual written consent.",
                "4. Termination: either party may terminate with 60 days prior written notice.",
                "5. Confidentiality and data protection obligations survive termination for 3 years.",
            ],
        ],
    )

    write_pdf(
        base / "Legal_Notice_Acme_to_Beta.pdf",
        "LEGAL NOTICE - Acme Advisory Pvt Ltd to Beta Industries Ltd",
        [
            [
                "Our client Acme Advisory Pvt Ltd has instructed us that invoice INV-2025-0142 dated "
                "31 March 2025 for Rs. 141,600 remains unpaid despite reminders.",
                "You are hereby called upon to pay Rs. 141,600 together with interest within 15 days "
                "of receipt of this notice, failing which legal proceedings will be initiated.",
                "Issued on 20 May 2025 by Rao & Associates, Advocates, Mumbai.",
            ],
        ],
    )


def generate_smb_ops() -> None:
    base = OUT / "smb-ops"

    write_pdf(
        base / "Employee_Leave_Policy.pdf",
        "EMPLOYEE LEAVE POLICY - Acme Advisory Pvt Ltd - Effective 1 April 2025",
        [
            [
                "1. Annual leave: 18 days of paid annual leave per calendar year.",
                "2. Sick leave: 12 days per year; a medical certificate is required for absences "
                "longer than 3 consecutive days.",
                "3. Casual leave: 10 days per year.",
                "4. Approval: all leave must be approved by the reporting manager at least 3 days "
                "in advance, except sick leave.",
                "5. Carry forward: up to 5 unused annual leave days may be carried forward to the "
                "next calendar year; casual leave cannot be carried forward.",
            ],
        ],
    )

    write_pdf(
        base / "Purchase_Order_PO-2214.pdf",
        "PURCHASE ORDER PO-2214 - Acme Advisory Pvt Ltd",
        [
            [
                "Vendor: Beta Associates, Pune.",
                "PO date: 10 April 2025.",
                "Item: Legal review of employment contract templates - quantity 1 - amount Rs. 59,000.",
                "Requested delivery date: 20 April 2025.",
                "Payment terms: net 15 days after satisfactory delivery and invoice.",
                "Approved by: Finance Manager. Total order value: Rs. 59,000 plus GST.",
            ],
        ],
    )

    write_pdf(
        base / "SOP_Invoice_Approval.pdf",
        "STANDARD OPERATING PROCEDURE - VENDOR INVOICE APPROVAL",
        [
            [
                "1. Finance team verifies the invoice against the purchase order and vendor GSTIN.",
                "2. Invoices up to Rs. 50,000 are approved by the Finance Manager.",
                "3. Invoices above Rs. 50,000 up to Rs. 2,00,000 require Finance Manager plus "
                "Managing Partner approval.",
                "4. Invoices above Rs. 2,00,000 require Director approval.",
                "5. Approved invoices are scheduled for payment within 15 days; all approvals are "
                "logged in the accounts system.",
            ],
        ],
    )

    write_pdf(
        base / "HR_Offer_Letter_Sample.pdf",
        "OFFER LETTER - Sample - Acme Advisory Pvt Ltd",
        [
            [
                "Position: Audit Analyst. Reporting to: Audit Manager. Date of joining: 1 May 2025.",
                "Annual compensation: Rs. 8.5 lakh per annum (CTC), including fixed salary of "
                "Rs. 7.2 lakh and performance bonus up to Rs. 1.3 lakh.",
                "Probation period: 6 months. Notice period during probation: 15 days.",
                "Confidentiality: the employee shall keep client information strictly confidential "
                "during and after employment.",
            ],
        ],
    )


def generate_research() -> None:
    base = OUT / "research"

    write_pdf(
        base / "Economic_Outlook_Summary_2025.pdf",
        "INDIA ECONOMIC OUTLOOK 2025 - Research Summary (fictional sample)",
        [
            [
                "1. Growth",
                "Real GDP growth is projected at 6.8 percent for FY 2025-26, supported by public "
                "capital expenditure and stronger rural consumption. FY 2024-25 growth is estimated "
                "at 6.4 percent.",
                "2. Inflation",
                "Consumer price inflation is expected to average 4.5 percent, within the central bank "
                "target band of 2 to 6 percent. Food inflation remains the main risk.",
            ],
            [
                "3. Monetary policy",
                "The policy repo rate remains at 6.25 percent. The central bank has signalled a "
                "cautious easing stance and a data-dependent approach to future cuts.",
                "4. External sector",
                "The current account deficit is projected at 1.1 percent of GDP. Forex reserves cover "
                "about 11 months of imports.",
                "5. Fiscal outlook",
                "The fiscal deficit target is 4.9 percent of GDP for FY 2025-26, down from 5.6 percent "
                "in FY 2024-25.",
            ],
        ],
    )

    write_pdf(
        base / "Annual_Report_Sunrise_Industries_2025.pdf",
        "SUNRISE INDUSTRIES LIMITED - Annual Report Summary FY 2024-25 (fictional sample)",
        [
            [
                "Business overview: Sunrise Industries manufactures industrial pumps and valves with "
                "plants in Pune and Coimbatore and exports to 24 countries.",
                "Financial highlights FY 2024-25: Revenue from operations Rs. 1,250 crore (previous "
                "year Rs. 1,120 crore). EBITDA Rs. 210 crore. Profit after tax Rs. 118 crore.",
                "Capital expenditure during the year was Rs. 200 crore, mainly for the new Coimbatore "
                "facility and automation of the Pune plant.",
                "Order book at 31 March 2025: Rs. 1,480 crore. Net debt to equity: 0.3 times.",
            ],
            [
                "Management discussion: export realisations improved on favourable currency movement. "
                "Raw material prices for castings were stable.",
                "Dividend: the board recommended a dividend of Rs. 4 per equity share for FY 2024-25.",
                "Outlook: management expects 12 to 15 percent revenue growth in FY 2025-26 led by "
                "export orders and the new facility.",
            ],
        ],
    )


def generate_archive() -> None:
    base = OUT / "archive"
    docs = {
        "Tender_Notice_2025_17.pdf": (
            "TENDER NOTICE NO. 17/2025 - Public Works Circle",
            "Sealed bids are invited for annual maintenance of the administrative building. "
            "Estimated cost: Rs. 42 lakh. Bid submission deadline: 25 July 2025. "
            "Bid security: Rs. 84,000. Contract period: 12 months.",
        ),
        "Safety_Manual_Rev3.pdf": (
            "SAFETY MANUAL - Revision 3",
            "All personnel must wear helmets and safety shoes in the plant area. "
            "Fire extinguishers are checked monthly. Incident reporting must be completed within "
            "24 hours. Emergency assembly point: north gate parking.",
        ),
        "Vendor_Registration_Form.pdf": (
            "VENDOR REGISTRATION FORM",
            "Fields: legal name, GSTIN, PAN, address, bank account, contact person, "
            "categories supplied, turnover of last three years. Documents required: GST certificate, "
            "PAN card, cancelled cheque and two references.",
        ),
        "Compliance_Checklist_2025.pdf": (
            "ANNUAL COMPLIANCE CHECKLIST 2025",
            "Items: annual return filing, board meeting minutes, statutory audit, tax audit, "
            "GST annual return, PF and ESI deposits, professional tax payment, insurance renewal. "
            "Owner: Company Secretary. Review frequency: quarterly.",
        ),
        "Fire_Safety_Procedure.pdf": (
            "FIRE SAFETY PROCEDURE",
            "On detecting smoke: raise the alarm and call the fire desk at extension 101. "
            "Use the nearest extinguisher only for small fires. Evacuate via the nearest staircase; "
            "do not use lifts. Floor wardens report headcount at the assembly point.",
        ),
        "Office_Asset_Register.pdf": (
            "OFFICE ASSET REGISTER - Extract",
            "Laptop pool: 24 units. Meeting room projectors: 3 units. Printers: 4 units. "
            "Servers: 2 units in the server room. Asset tags start with AST-2025-.",
        ),
        "IT_Security_Policy.pdf": (
            "IT SECURITY POLICY",
            "Passwords must be at least 12 characters and rotated every 90 days. "
            "Multi-factor authentication is mandatory for email and VPN. "
            "Company data must not be stored on personal cloud accounts. "
            "Lost devices must be reported within 2 hours.",
        ),
        "Travel_Reimbursement_Policy.pdf": (
            "TRAVEL REIMBURSEMENT POLICY",
            "Air travel: economy class for journeys under 4 hours, premium economy otherwise. "
            "Hotel limit: Rs. 6,000 per night in metro cities. Daily allowance: Rs. 800. "
            "Claims must be filed within 15 days with original bills.",
        ),
    }
    for filename, (title, body) in docs.items():
        write_pdf(base / filename, title, [[body]])


def generate_ocr() -> None:
    write_scanned(
        OUT / "ocr" / "Scanned_Invoice_Acme.pdf",
        "TAX INVOICE (SCANNED COPY)",
        [
            "Vendor: Acme Advisory Pvt Ltd",
            "Invoice number: INV-2025-0142",
            "Invoice date: 31 March 2025",
            "Currency: INR",
            "Total amount: Rs. 141,600",
            "Services: Statutory audit and advisory retainer",
        ],
    )


def main() -> None:
    generate_ca_finance()
    generate_legal()
    generate_smb_ops()
    generate_research()
    generate_archive()
    generate_ocr()

    readme = f"""# IntelliDocs sample documents (synthetic)

All records are fictional and generated by `scripts/generate_sample_docs.py`.
Upload PDFs from `http://localhost:3100/documents`.

## Sets

| Folder | Domain | Use for |
| --- | --- | --- |
| `ca-finance/` | CA / finance | Chat, search, year-on-year comparison, invoice extraction |
| `legal/` | Legal | NDA version comparison, clause search, extraction |
| `smb-ops/` | SMB / ops | Policies, SOPs, purchase order Q&A |
| `research/` | Research | Multi-document synthesis with citations |
| `archive/` | Bulk collections | Bulk upload (8 short docs), keyword search |
| `ocr/` | OCR | Image-only scanned invoice (needs Tesseract to read text) |

## Suggested manual tests

1. **Chat / citations** (upload the two financial statements + one invoice):
   - `What was the revenue in FY 2025 and how much did it grow?` -> Financials 2025 page 1.
   - `What happened to trade payables?` -> decrease of three percent.
   - `Which invoice is unpaid and what is the total amount?` -> INV-2025-0142, Rs. 141,600.
2. **Compare**: Balance_Sheet_Acme_2025 vs Balance_Sheet_Acme_2024 (aspects: Revenue, Profitability,
   Borrowings). Also NDA v1 vs v2 (aspects: Term, Jurisdiction, Notice period, Non-solicitation).
3. **Extract**: select both invoices, use this schema:
```json
{INVOICE_SCHEMA}
```
4. **Bulk**: upload everything in `archive/` in one go, then search "fire extinguisher", "travel".
5. **OCR**: upload `ocr/Scanned_Invoice_Acme.pdf`; with Tesseract installed the pages show
   "OCR used"; without it the text is empty (expected on hosts without Tesseract).
6. **Duplicate guard**: upload the same PDF twice -> 409 duplicate document.
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    print(f"Sample docs written to {OUT}")


if __name__ == "__main__":
    main()
