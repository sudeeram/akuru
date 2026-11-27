"""Exercise old Topic-chat records through the compatibility configuration."""
import os

# Topic-chat fixtures cover legacy transcripts and source permissions. The
# retirement tests opt into the production default explicitly.
os.environ["AKURU_TUTOR_SUBJECT_CHAT_ONLY"] = "false"
