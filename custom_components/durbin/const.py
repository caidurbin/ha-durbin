"""Constants for Durbin Custom Tools."""

DOMAIN = "durbin"
NAME = "Durbin Custom Tools"

# The integration serves its dashboard cards from its own folder, and the
# music shortcut artwork it downloads from the config folder.
FRONTEND_URL = f"/{DOMAIN}/frontend"
CARDS_FILE = "durbin-cards.js"
ART_URL = f"/{DOMAIN}/music_shortcuts/art"
ART_DIR = (DOMAIN, "music_shortcuts", "art")
