"""Central settings for the Anonymizer app."""

APP_NAME = "Anonymizer"
VERSION = "0.3.4"

# The server only listens on the local machine: documents never leave it.
HOST = "127.0.0.1"
PORT = 8765

OUTPUT_PREFIX = "anonym_"
REPORTS_DIRNAME = "_anonymizer_reports"

# Size of the text chunks sent to Presidio (characters). Chunks are cut at line ends.
SEGMENT_SIZE = 20_000

DEFAULT_THRESHOLD = 0.6     # for names, places, organisations (found by the language model)
# Numbers and codes found by patterns/checksums (phone, IBAN, BSN, postcode, …) have their own,
# lower scores (phone numbers score 0.4); they use this threshold so ticking them always works.
PATTERN_THRESHOLD = 0.35

# spaCy models per language, best first. The first installed one is used.
MODEL_CANDIDATES = {
    "en": ["en_core_web_lg", "en_core_web_md", "en_core_web_sm"],
    "nl": ["nl_core_news_lg", "nl_core_news_md", "nl_core_news_sm"],
}
LANGUAGE_NAMES = {"en": "English", "nl": "Dutch"}

# (entity id, label, ticked by default)
ENTITY_CATALOG = [
    ("PERSON", "Person names", True),
    ("EMAIL_ADDRESS", "E-mail addresses", True),
    ("LOCATION", "Locations / addresses", True),
    ("ORGANIZATION", "Organisations", True),
    ("PHONE_NUMBER", "Phone numbers", False),
    ("IBAN_CODE", "IBAN bank accounts", False),
    ("CREDIT_CARD", "Credit card numbers", False),
    ("NL_BSN", "BSN (Dutch citizen service number)", False),
    ("NL_POSTCODE", "Dutch postcodes", False),
    ("NL_KVK", "KvK numbers (Chamber of Commerce)", False),
    ("NL_LICENSE_PLATE", "Dutch license plates", False),
    ("IP_ADDRESS", "IP addresses", False),
    ("URL", "Web addresses (URL)", False),
    ("CRYPTO", "Crypto wallet addresses", False),
    ("DATE_TIME", "Dates and times (noisy)", False),
    ("NRP", "Nationality / religious / political group", False),
    ("MAC_ADDRESS", "MAC addresses", False),
]

# Entity types matched case-sensitively when propagating (names: "Mark" ≠ "mark").
CASE_SENSITIVE_TYPES = {"PERSON", "LOCATION", "ORGANIZATION", "NRP"}

# Hidden content to clean in Office/PDF files (all ticked by default).
HIDDEN_DATA_OPTIONS = [
    ("metadata", "Document properties / metadata (author, title, last modified by…)"),
    ("comments", "Comments and notes"),
    ("tracked_changes", "Tracked changes / revision history"),
    ("headers_footers", "Headers and footers"),
    ("footnotes", "Footnotes and endnotes"),
    ("speaker_notes", "Speaker notes (PowerPoint)"),
    ("annotations", "Annotations, form fields and bookmarks (PDF)"),
    ("hidden_content", "Hidden text, sheets and slides"),
]

REPLACEMENT_MODES = {
    "tag": "<ENTITY_TYPE>",
    "numbered": "<ENTITY_TYPE_n>",
    "replaced": "<replaced>",
    "custom": "Custom text",
}

CONFLICT_POLICIES = {
    "overwrite": "Overwrite",
    "skip": "Skip file",
    "number": "Add a number",
}
