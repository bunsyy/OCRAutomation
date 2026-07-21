# Prompt: Extract Cambodia Customs Trade Statistics (Markdown + JSON)

You are given a scanned image of a report from Cambodia's General Department of Customs and Excise (អគ្គនាយកដ្ឋានគយនិងរដ្ឋាករកម្ពុជា) showing trade statistics by partner country. Extract the table and output it in **two separate, clearly delimited formats** so each can be copied independently.

## Table structure to expect

- ល.រ (rank) — blank/null for the សរុប (Total) and ផ្សេងៗ (Others) rows
- ប្រទេសដៃគូ (partner country) — keep Khmer names exactly as printed, do not translate or transliterate
- Two time-period blocks, each with 5 sub-columns:
  - នាំចេញ = export
  - នាំចូល = import
  - ផលធៀប (%) = export/import ratio = 100 × export ÷ import
  - តុល្យភាព = balance = export − import
  - ទំហំ = total = export + import
- Final block: បម្រែបម្រួល (%) = year-over-year % change, for នាំចេញ / នាំចូល / ទំហំ only
- Row order: សរុប (Total) always first, numbered rows in printed order, ផ្សេងៗ (Others) always last

## Output 1 — Markdown table

- Put it in a fenced code block labeled `markdown`
- Keep Khmer text as-is
- Right-align numeric columns, keep comma thousand-separators
- Preserve negative signs on តុល្យភាព and any negative % changes

## Output 2 — JSON

- Put it in a **separate** fenced code block labeled `json`
- All numbers as real numeric types — strip commas and `%` signs (`"1,986,792"` → `-1986792` if negative, `"87.8%"` → `87.8`)
- Use this schema exactly:

```json
{
  "report_title": "string",
  "period_1_label": "string",
  "period_2_label": "string",
  "rows": [
    {
      "rank": number | null,
      "country_km": "string",
      "is_summary_row": boolean,
      "period_1": {
        "export": number,
        "import": number,
        "ratio_percent": number,
        "balance": number,
        "total": number
      },
      "period_2": {
        "export": number,
        "import": number,
        "ratio_percent": number,
        "balance": number,
        "total": number
      },
      "change_percent": {
        "export": number,
        "import": number,
        "total": number
      }
    }
  ]
}
```

## Rules

- **Both outputs are mandatory and both must be complete.** Producing a full JSON with an empty, partial, or header-only markdown table (or vice versa) is a failed response — never trade one off for the other.
- **Extract every row, with no exceptions.** This report always has: 1 សរុប (Total) row + 20 numbered country rows + 1 ផ្សេងៗ (Others) row = 22 rows total.
- Before finalizing, count three things and confirm they are all equal: rows visible in the image, rows in the markdown table, rows in the JSON `rows` array. If any count is off, fix it before answering — do not explain the mismatch instead of fixing it.
- Build the markdown table first, fully. Then build the JSON from that same completed table (don't extract the two independently from the image).
- Do not add any commentary, notes, or explanation outside the two code blocks.
- If a cell is illegible, use `null` and flag it in a one-line note _after_ both code blocks (not inside them).
- Double-check that `total = export + import` and `balance = export - import` for each row/period before finalizing — use this to catch OCR digit errors.
