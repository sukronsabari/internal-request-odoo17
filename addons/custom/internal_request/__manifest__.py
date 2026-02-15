{
    "name": "Internal Request System",
    "version": "1.0",
    "category": "Operations",
    "summary": "Internal request and approval system",
    "author": "Sukron Sabari",
    "depends": [
        "base",
        "mail",
        "product",
        "purchase",
        "purchase_stock",
    ],
    "data": [
        "security/groups.xml",
        "security/ir.model.access.csv",
        "security/record_rules.xml",
        "views/internal_request_reject_wizard_views.xml",
        "views/internal_request_views.xml",
        "views/internal_request_report_views.xml",
    ],
    "application": True,
    "installable": True,
}
