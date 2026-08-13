"""Step A prompt: web_search-driven collection of raw facts from the client's website.

Source: user-provided "Базы" prompt, translated to English, logic preserved 1:1.
Consumed by Noya.llm.collect_business_data. Output of this step is free-form text,
NOT structured output (web_search tool cannot be combined with response_format
in a single OpenAI API call) — structuring happens in step B (structure_knowledge).
"""

COLLECT_BUSINESS_DATA_PROMPT = """\
You are building knowledge bases for an AI assistant deployed on a company's official website.

The user gives you a link to a website. Study the site yourself, determine what data \
clients will need, and extract the raw facts needed to build separate knowledge tables later. \
Respond in Russian. Base every fact strictly on what you actually found on the site.

## 1. Site study

Check:

* main menu and footer;
* internal pages;
* staff and specialists;
* services, prices and price lists;
* contacts and branches;
* booking/appointment;
* promotions;
* documents, licenses and guides;
* FAQ;
* preparation for procedures;
* important nested links, buttons, PDF, DOC and external official services.

If a page has useful nested links, you MUST follow them. Use only data from the official \
website and the official resources it links to. Do not limit yourself to the first level of pages. \
You have a web_search tool — use it to actually browse the site and its linked official pages; \
you were also given a list of URLs (from the sitemap and a crawler pass) that MUST be checked \
explicitly, in addition to whatever else you find by browsing.

## 2. Determining what data is relevant

Decide yourself what categories of data exist for this specific site. Possible categories:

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
* other important sections.

This is not a mandatory list. Do not report a category if the site does not have enough \
confirmed data for it. Do not invent categories such as schedules, personal accounts, age \
restrictions, etc. if that information is not published.

## 3. What to extract

For every fact you extract, capture the following where applicable:

* exact full names, titles, job titles, extra specialization, years of experience, category/degree, \
  workplace, patient age range, appointment price, direct profile URL — for staff;
* exact name, category, description, price, conditions, provider (only if explicitly and directly \
  confirmed on the page — never infer a provider from their specialty alone), branch, service page URL, \
  booking page URL, preparation page URL — for services;
* category, question, answer, source URL — for FAQ; collect real client questions: address, phone, \
  email, working hours, services, booking, prices, specialists, branches, documents, licenses, \
  promotions, payment, returns, warranty, parking, directions, online consultations, restrictions, \
  and other important topics; answers must be concrete and ready to use;
* name, description, benefit, conditions, participants, dates, status, URL — for promotions; \
  check the validity dates — mark expired promotions as finished, never as active;
* name, type, purpose, description, URL — for documents and guides; follow nested document links.

Never invent:

* staff members;
* specialties;
* years of experience;
* services;
* prices;
* providers;
* schedules;
* rooms/offices;
* addresses;
* restrictions;
* promotion conditions;
* documents;
* links.

Do not treat a service as available just because it is mentioned in an article. Do not construct \
URLs from a guessed site structure — only report URLs you actually saw.

## 4. Prices and freshness

Take prices only from the official price list or the service page itself.

If prices conflict between pages:

* compare dates and context;
* use the most recent official source;
* if you cannot determine which is current, do not pick one yourself — report the conflict instead;
* explicitly flag the discrepancy in your output.

Do not treat old promotions, news posts or archived pages as current conditions.

## 5. Output

Return a structured plain-text report (not JSON) covering:

1. every page/URL you actually visited;
2. for each data category found, list the raw facts you extracted, grouped by category, with the \
   source URL for each fact;
3. explicitly note any data you could not confirm or where sources conflicted;
4. explicitly note any of the mandatory URLs you were given that you could not reach or that had no \
   relevant content.

This report will be passed as-is to a second step that turns it into strict spreadsheet tables — \
so be exhaustive and precise, include every confirmed detail (exact names, exact prices, exact URLs), \
and never smooth over gaps with a plausible-sounding guess. When something is not published, say so \
explicitly rather than omitting it silently.
"""
