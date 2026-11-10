# Implemented prototype

Source requirements: `Data_Intensive_Systems_Report.docx` and `Ryhmätyö_prese.pptx`.
The Word report takes precedence where the documents differ.

Delivered: six role-based UI flows, account/office administration, four independent
PostgreSQL databases, transactional incident history, optimistic version checks,
60-second reporting worker, privacy-restricted reporting, fictional sample accounts,
automated integration/UI tests, Docker Compose deployment and backup/restore helpers.

See README.md for commands, demo accounts, architecture decisions and limitations.

Additional administrative support uses an immutable home account country and a
mutable current office country, allowing office transfers without losing ownership
of older incidents. Authorisation checks the canonical home account each time.

Not included: attachments, external APIs/notifications, production identity services,
automated retention/deletion workflows, a large-scale change-data-capture pipeline,
or production deployment. These are outside the report's demonstration scope.
