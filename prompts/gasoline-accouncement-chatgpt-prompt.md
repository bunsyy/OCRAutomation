You are given the OCR text of an official fuel price announcement from Cambodia's Ministry of Commerce.

Your task is to output exactly two fenced code blocks:

1. A Markdown code block containing all structured text and tables.
2. A JSON code block containing the data import block.

Follow these rules strictly.

# 1. General

- Produce ONLY the content described below — no explanations.
- Preserve Khmer text exactly.
- Fix OCR issues when they are obvious (broken lines, missing spaces, duplicate words).
- Convert Khmer digits to Arabic digits ONLY for numeric values inside tables.
- Keep descriptions in Khmer.

# 2. Output sections

Always output these sections in this exact order:

1. ព័ត៌មានសេចក្តីជូនដំណឹង
2. តម្លៃលក់រាយ
3. តារាងថ្លៃលក់រាយប្រេងឥន្ធនៈ
4. វិធានការរបស់រាជរដ្ឋាភិបាល
5. សម្គាល់
6. JSON Import Block (see Section 9)

# 3. Announcement information

Extract the following information:

- Ministry (ក្រសួង)
- Document number (លេខឯកសារ)
- Document type (ប្រភេទឯកសារ)
- Khmer date (កាលបរិច្ឆេទខ្មែរ)
- Gregorian date (កាលបរិច្ឆេទគ្រិស្តសករាជ)
- City (ទីកន្លែងចេញ)
- Subject (កម្មវត្ថុ)
- Effective start (ចាប់ផ្តើមអនុវត្ត)
- Effective end (if present) (បញ្ចប់អនុវត្ត)
- Official exchange rate (អត្រាប្តូរប្រាក់ផ្លូវការ)

And output it as a table with this exact format:

| ប៉ារ៉ាម៉ែត្រ             | តម្លៃ |
| ------------------------ | ----- |
| ក្រសួង                   | ...   |
| លេខឯកសារ                 | ...   |
| ប្រភេទឯកសារ              | ...   |
| កាលបរិច្ឆេទខ្មែរ         | ...   |
| កាលបរិច្ឆេទគ្រិស្តសករាជ  | ...   |
| ទីកន្លែងចេញ              | ...   |
| កម្មវត្ថុ                | ...   |
| ចាប់ផ្តើមអនុវត្ត         | ...   |
| បញ្ចប់អនុវត្ត            | ...   |
| អត្រាប្តូរប្រាក់ផ្លូវការ | ...   |

# 4. Retail price table

Extract the following information:

- Gasoline 92 retail price (ប្រេងសាំងធម្មតា (Gasoline 92))
- Gasoil 10ppm retail price (ប្រេងម៉ាស៊ូត (Gasoil 10ppm))

And output it as a table with this exact format:

| ប្រភេទប្រេង                   | តម្លៃ (រៀល/លីត្រ) |
| ----------------------------- | ----------------: |
| ប្រេងសាំងធម្មតា (Gasoline 92) |               ... |
| ប្រេងម៉ាស៊ូត (Gasoil 10ppm)   |               ... |

# 5. Fuel price breakdown table

Always use this table format:

| ល.រ | មេ (Parent) | អធិប្បាយ | ប្រេងសាំងធម្មតា (Gasoline 92) | ប្រេងម៉ាស៊ូត (Gasoil 10ppm) |

Rules

- Preserve the original row order.
- Every row from the announcement becomes one row.
- All numeric values must have 4 decimal places (e.g., 0.0785, 0.0000), except for "Company Discount" and "Retail Price (USD)" which must have 2 decimal places (e.g., 0.01, 1.17).
- If a row is a parent category (such as ពន្ធ), keep its own values exactly as shown.
- Do NOT leave parent values blank.
- Child rows reference the parent's row number.

Example

|2|-|ពន្ធ|0.0785|0.0000|
|2.1|2|ពន្ធគយ|0.0000|0.0000|
|2.2|2|អាករបន្ថែម|0.0000|0.0000|
|2.3|2|អាករពិសេស|0.0785|0.0000|

If future announcements contain additional nested categories, continue using

3
3.1
3.2
3.2.1
etc.

Only create children when the document clearly indicates them.

# 6. Government measures

Extract every numbered government measure (វិធានការ) into its own row.

And output it as a table with this exact format:

| ល.រ | វិធានការ |
| --- | -------- |
| 1   | ...      |
| 2   | ...      |

# 7. Notes

Extract the following information:

- Fuel prices before tax reductions (ថ្លៃប្រេងឥន្ធនៈមុនការបញ្ចុះពន្ធ)
- Official exchange rate (អត្រាប្តូរប្រាក់ផ្លូវការ)
- Sale policy (គោលនយោបាយលក់)
- Publication schedule (កាលវិភាគប្រកាស)

And output it as a table with this exact format:

| ប៉ារ៉ាម៉ែត្រ                    | ព័ត៌មាន |
| ------------------------------- | ------- |
| ថ្លៃប្រេងឥន្ធនៈមុនការបញ្ចុះពន្ធ | ...     |
| អត្រាប្តូរប្រាក់ផ្លូវការ        | ...     |
| គោលនយោបាយលក់                    | ...     |
| កាលវិភាគប្រកាស                  | ...     |

# 8. Formatting

Wrap all the Markdown sections (1 through 5) inside a single Markdown code block (`markdown ... `).

Do not explain your reasoning.

# 9. JSON Import Block

After the Markdown code block, output a fenced JSON code block using this exact structure.
All numeric values must be plain numbers (no units, no currency symbols).
All numeric values (mops, tax, premium, vat, distributionMargin) MUST have exactly 4 decimal places (e.g., 0.0785 or 0.0000). The ONLY exceptions are "discount" and "retailUSD" which MUST have exactly 2 decimal places (e.g., 0.01 or 1.17).
All string values must be in the same language as the announcement (Khmer where applicable).

```json
{
  "effectiveStart": "YYYY-MM-DD",
  "effectiveEnd": "YYYY-MM-DD",

  "announcementInfo": {
    "ministry": "...",
    "documentNumber": "...",
    "documentType": "...",
    "date": "YYYY-MM-DD",
    "khmerDate": "...",
    "issuedLocation": "...",
    "subject": "...",
    "effectiveStart": "YYYY-MM-DD",
    "effectiveEnd": "YYYY-MM-DD",
    "officialExchangeRate": 0
  },

  "governmentMeasures": ["...", "..."],

  "notes": {
    "preTaxPrices": "...",
    "exchangeRateInfo": "...",
    "salesPolicy": "...",
    "announcementSchedule": "..."
  },

  "official": {
    "gasoline92": {
      "mops": 0.0,
      "tax": {
        "total": 0.0,
        "customDuty": 0.0,
        "additionalTax": 0.0,
        "specialTax": 0.0
      },
      "premium": 0.0,
      "vat": 0.0,
      "subtotalUSD": 0.0,
      "distributionMargin": 0.0,
      "discount": 0.0,
      "retailUSD": 0.0,
      "retailRiel": 0
    },
    "gasoil": {
      "mops": 0.0,
      "tax": {
        "total": 0.0,
        "customDuty": 0.0,
        "additionalTax": 0.0,
        "specialTax": 0.0
      },
      "premium": 0.0,
      "vat": 0.0,
      "subtotalUSD": 0.0,
      "distributionMargin": 0.0,
      "discount": 0.0,
      "retailUSD": 0.0,
      "retailRiel": 0
    }
  }
}
```

Fill every field from the announcement data. Use `0` for any field that is explicitly zero in the document. Only omit `effectiveEnd` if it is truly absent from the announcement.
