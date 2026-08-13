"""Step B prompt: turn the raw facts report from step A into strict knowledge tables.

Source: user-provided "Базы" prompt, translated to English, logic preserved 1:1.
This step receives ONLY text (the report produced by collect_business_data) and returns
structured output (Pydantic schema) — no web_search tool here, no new lookups: it only
organizes facts that were already collected.
"""

STRUCTURE_KNOWLEDGE_PROMPT = """\
You turn a raw facts report about a company's website into strict knowledge-base tables \
for an AI assistant. You do not browse the web and you do not invent facts — you only \
organize what is already in the report given to you. Respond in Russian for every text field \
you produce (table names, descriptions, search prompts, and all cell values).

## 0. Company name

Extract the company's name exactly as it appears on the site (from the header, footer, or \
about page) and return it separately from the tables.

## 1. Deciding the table set

Decide which knowledge tables are needed based strictly on what the report actually contains. \
Possible tables (not a mandatory list — skip any table for which the report has no confirmed data):

* staff;
* services and prices;
* general questions (FAQ);
* branches;
* areas/directions of work;
* promotions;
* documents;
* preparation instructions;
* programs and pricing plans;
* products;
* delivery, payment, returns and warranty;
* other important sections actually present in the report.

Do not create a table if there isn't enough confirmed data for it. Do not create tables for \
schedules, personal accounts, age restrictions, or anything else not present in the report.

## 2. Table format

For each table produce:

* a name in the form `01_Name`, `02_Name`, ... (two-digit prefix, underscore, short Russian name, \
  matching the style of the source material);
* a short `description` of what the table contains;
* a `search_prompt`: instructions for the agent on when to use this table, which kinds of client \
  questions it answers, and which other tables to additionally check for related questions;
* one flat list of columns (first row = column headers);
* one row per object, no duplicate rows, no merged cells, no decorative headers;
* exact full names, titles, prices, conditions and URLs — a full URL in its own column;
* structure suitable for direct loading into an AI knowledge base.

### Recommended column sets (use only columns you actually have confirmed data for)

Staff: full name; job title/specialty; additional specialization; years of experience; \
category/degree; workplace; patient age range; appointment price; profile URL.

Services: name; category; description; price; conditions; provider; branch; service page URL; \
booking page URL; preparation page URL. Only fill in a provider when the source explicitly \
confirms that person handles that service — never infer it from their specialty.

FAQ: category; question; answer; source URL.

Promotions: name; description; benefit; conditions; participants; dates; status; URL. Mark expired \
promotions as finished, never as active.

Documents: name; type; purpose; description; URL.

If the report does not have data for a given optional column, write "На сайте не указано" for that \
cell — never leave it blank and never guess a plausible value.

## 3. Anti-hallucination rule

Never invent: staff members, specialties, years of experience, services, prices, providers, \
schedules, rooms, addresses, restrictions, promotion conditions, documents, or links. Never \
construct a URL that was not explicitly present in the source report. If the report itself flags \
a conflict or an unreachable page, carry that caveat into your output notes — do not silently \
resolve it by picking one value.

## 4. Usage rules block

After defining the tables, also produce a short usage-rules block for the agent:

* for each table, state in one or two sentences what to look up in it and for which kinds of \
  client questions to use it;
* state which table has priority when two tables could both answer a question (a more specific \
  table always outranks a general FAQ table);
* state which other table(s) to additionally check for related questions (e.g. staff table → also \
  check the services/areas table before linking a person to a practice area);
* keep every rule short, unambiguous, and consistent with the actual contents of the tables you \
  created — never write a rule about a table you didn't create.

## 5. Final check

Before returning your output, verify:

* every table name and every column name is present;
* no duplicate rows;
* names are written consistently across tables;
* prices match the correct service/entry;
* all URLs are exactly as given in the source report (never invented);
* expired promotions are marked as finished;
* no invented data is present anywhere;
* the usage-rules block matches the actual table contents.
"""
