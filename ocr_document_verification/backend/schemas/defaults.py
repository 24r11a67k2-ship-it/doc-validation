from typing import Any

BUILTIN_SCHEMAS: list[dict[str, Any]] = [
    {
        "slug": "identity_profile",
        "name": "Identity / Personal Profile",
        "document_type": "identity_profile",
        "version": "1.0.0",
        "description": "Personal identity verification schema for name, age, email, phone number, and date.",
        "is_builtin": True,
        "fields": [
            {
                "name": "name",
                "label": "Name",
                "type": "text",
                "required": True,
                "fuzzy": True,
                "aliases": ["Full Name", "Candidate Name", "Applicant Name", "User Name", "Customer Name"],
                "expected_format": "Non-empty full name",
            },
            {
                "name": "age",
                "label": "Age",
                "type": "integer",
                "required": True,
                "min_value": 0,
                "aliases": ["Years", "Age in Years", "Current Age"],
                "expected_format": "Non-negative whole number (e.g., 25)",
            },
            {
                "name": "email",
                "label": "Email",
                "type": "email",
                "required": True,
                "aliases": ["Email Address", "E-mail", "Mail ID", "Contact Email", "Work Email"],
                "expected_format": "Valid email address (e.g., user@example.com)",
            },
            {
                "name": "phone_number",
                "label": "Phone Number",
                "type": "phone",
                "required": True,
                "aliases": ["Phone", "Mobile", "Mobile Number", "Contact Number", "Contact No", "Telephone"],
                "expected_format": "Phone number with 7–15 digits",
            },
            {
                "name": "date",
                "label": "Date",
                "type": "date",
                "required": True,
                "aliases": ["DOB", "Date of Birth", "Issue Date", "Created Date", "Record Date"],
                "expected_format": "YYYY-MM-DD or unambiguous date (e.g., 22/12/2026, 22 Dec 2026)",
            },
        ],
        "business_rules": [],
    },
]