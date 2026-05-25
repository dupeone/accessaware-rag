AccessAware RAG demo text corpus

These files were converted from the uploaded synthetic Contoso/Northwind demo PDFs so they can be uploaded through the current .txt-only AccessAware RAG ingestion endpoint.

Recommended classifications for demo upload:
- Benefit_Options.txt: internal
- employee_handbook.txt: internal
- Northwind_Health_Plus_Benefits_Details.txt: restricted
- Northwind_Standard_Benefits_Details.txt: restricted
- PerksPlus.txt: internal
- role_library.txt: internal or restricted

Recommended demo rule:
- public.user@example.com should not retrieve these documents.
- internal.user@example.com can answer general handbook/perks/benefit option questions.
- restricted.user@example.com can answer detailed health plan questions.
- confidential.user@example.com can see everything.

Note: These documents appear to be demo/synthetic Contoso/Northwind materials, not real employer files. Do not mix real PHI, HR records, contracts, or confidential work documents into this demo corpus.
