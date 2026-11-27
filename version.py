"""Single source of release metadata."""

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-3459A0FA2C18F939ACB8942BC0C8D37C'
MICHILIVE_PRODUCT_ID = 'da6a3ca5-1560-43e9-82b9-b06089e3b1e8'

APP_VERSION = "1.0.0-rc.1"
WINDOWS_VERSION = (1, 0, 0, 0)
PRODUCT_NAME = "MichiLive"
COMPANY_NAME = "Akaya"
FILE_DESCRIPTION = "MichiLive — Your streaming companion"
COPYRIGHT = "© 2026 Akaya"

if __name__ == "__main__":
    print(APP_VERSION)
