"""
YouTube Video Summarizer
========================
Author  : Mansoor Sarookh
Stack   : Streamlit + Groq API (free tier) + youtube-transcript-api

What the app does
-----------------
1. Takes a YouTube link (or a pasted transcript).
2. Produces a clean summary: Overview, Key Points, Key Takeaways, Conclusion.
3. Lets you ask follow-up questions about the video.

API key
-------
The Groq key is NEVER stored in this file. It is read from Streamlit secrets:
  - Local run    : create  .streamlit/secrets.toml  containing
                   GROQ_API_KEY = "your-key-here"
  - Streamlit Cloud : App settings -> Secrets -> paste the same line.
If no secret is found, the app asks for the key in the sidebar.

Run locally:  streamlit run app.py
"""

# ---------------------------------------------------------------------------
# 1. IMPORTS
# ---------------------------------------------------------------------------
import streamlit as st
from groq import Groq
from youtube_transcript_api import YouTubeTranscriptApi
from urllib.parse import urlparse, parse_qs

# ---------------------------------------------------------------------------
# 2. SETTINGS
# ---------------------------------------------------------------------------
# Free Groq model. If Groq retires it, check https://console.groq.com/docs/models
# and change only this line.
MODEL = "llama-3.3-70b-versatile"

# Long transcripts are trimmed so they fit inside Groq's free-tier token limits.
MAX_CHARS = 20000

# Page title, tab icon and layout (must be the first Streamlit call).
st.set_page_config(page_title="YouTube Video Summarizer", page_icon="🎬", layout="wide")


# ---------------------------------------------------------------------------
# 3. HELPER FUNCTIONS
# ---------------------------------------------------------------------------
def get_video_id(url: str):
    """Extract the 11-character video ID from the common YouTube link formats.

    Supports: youtube.com/watch?v=ID, youtu.be/ID, /shorts/ID, /embed/ID, /live/ID.
    Returns None if the link is not recognised.
    """
    parsed = urlparse(url.strip())
    host = parsed.hostname or ""

    if host == "youtu.be":                       # short link
        return parsed.path.lstrip("/") or None

    if "youtube.com" in host:                    # normal / shorts / embed / live
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [None])[0]
        if parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
            parts = parsed.path.split("/")
            return parts[2] if len(parts) > 2 else None
    return None


def get_transcript(url: str) -> str:
    """Download the video's captions and join them into one block of text."""
    video_id = get_video_id(url)
    if not video_id:
        raise ValueError("Could not find a video ID in that link.")

    # Tries English first, then Urdu, then Hindi captions.
    fetched = YouTubeTranscriptApi().fetch(video_id, languages=["en", "ur", "hi"])
    return " ".join(snippet.text for snippet in fetched)


def ask_groq(client: Groq, messages: list) -> str:
    """Send a chat history to Groq and return the model's reply as text.

    A low temperature keeps answers focused and factual.
    """
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=0.3,
    )
    return response.choices[0].message.content


# ---------------------------------------------------------------------------
# 4. SIDEBAR: CONFIGURATION + AUTHOR LINKS
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Configuration")

    # Preferred: read the key from Streamlit secrets (safe for GitHub).
    try:
        api_key = st.secrets["GROQ_API_KEY"]
    except Exception:
        api_key = ""

    if api_key:
        st.success("API key loaded from secrets ✅")
    else:
        # Fallback: let the user paste the key (hidden as a password field).
        api_key = st.text_input("Enter your Groq API key", type="password")
        st.caption("Free key: console.groq.com")

    st.divider()
    st.subheader("👨‍💻 Mansoor Sarookh")
    st.markdown(
        """
🎥 [YouTube](https://youtube.com/@MansoorSarookh)  
💼 [LinkedIn](https://linkedin.com/in/MansoorSarookh)  
💻 [GitHub](https://github.com/MansoorSarookh)  
📘 [Facebook](https://facebook.com/mansoorsarookh)  
📸 [Instagram](https://instagram.com/mansoorsarookh)  
🐙 [Kaggle](https://kaggle.com/mansoorsarookhh)  
🎵 [TikTok](https://tiktok.com/@mansoor.sarookh)
"""
    )


# ---------------------------------------------------------------------------
# 5. MAIN PAGE: INPUT + SUMMARY
# ---------------------------------------------------------------------------
st.title("🎬 YouTube Video Summarizer")
st.caption("Built by Mansoor Sarookh | Powered by Groq")

# Choose how to provide the video content.
mode = st.radio("Input type", ["YouTube link", "Paste transcript"], horizontal=True)

if mode == "YouTube link":
    user_input = st.text_input("Paste the YouTube link")
else:
    user_input = st.text_area("Paste the transcript here", height=200)

if st.button("✨ Summarize", type="primary"):
    if not api_key:
        st.error("Please add your Groq API key (secrets or sidebar).")
    elif not user_input.strip():
        st.error("Please provide a link or a transcript first.")
    else:
        try:
            # Step 1: get the text (from YouTube or from the pasted box).
            with st.spinner("Reading the video..."):
                text = get_transcript(user_input) if mode == "YouTube link" else user_input
            if not text.strip():
                raise ValueError("No text found. Try pasting the transcript instead.")
            text = text[:MAX_CHARS]

            # Step 2: ask the model for a structured summary.
            client = Groq(api_key=api_key)
            prompt = (
                "Summarize this video transcript in clean markdown with exactly "
                "these sections:\n"
                "## Overview\n## Key Points\n## Key Takeaways to Remember\n"
                "## Conclusion\n\n"
                "Use simple language and bullet points.\n\nTranscript:\n" + text
            )
            with st.spinner("Summarizing..."):
                summary = ask_groq(client, [{"role": "user", "content": prompt}])

            # Step 3: remember everything so it survives Streamlit reruns.
            st.session_state.transcript = text
            st.session_state.summary = summary
            st.session_state.chat = []          # reset chat for the new video

        except Exception as e:
            st.error(f"Something went wrong: {e}")
            if mode == "YouTube link":
                st.info(
                    "Tip: YouTube sometimes blocks transcript downloads from "
                    "cloud servers. Switch to 'Paste transcript' as a backup."
                )

# Show the saved summary (stays on screen while you chat below).
if "summary" in st.session_state:
    st.markdown(st.session_state.summary)


# ---------------------------------------------------------------------------
# 6. FOLLOW-UP QUESTIONS (CHAT)
# ---------------------------------------------------------------------------
if "summary" in st.session_state:
    st.divider()
    st.subheader("💬 Ask about the video")

    # Re-draw the earlier conversation.
    for role, message in st.session_state.chat:
        with st.chat_message(role):
            st.markdown(message)

    question = st.chat_input("Ask a follow-up question about the video...")
    if question:
        with st.chat_message("user"):
            st.markdown(question)

        # The system message gives the model the transcript and a safety rule:
        # answer only from the video, so it does not invent facts.
        messages = [{
            "role": "system",
            "content": "Answer using only this video transcript. If the answer "
                       "is not in it, say so.\n\nTranscript:\n"
                       + st.session_state.transcript,
        }]
        # Add earlier turns so follow-ups make sense in context.
        for role, message in st.session_state.chat:
            messages.append({"role": role, "content": message})
        messages.append({"role": "user", "content": question})

        with st.chat_message("assistant"):
            try:
                with st.spinner("Thinking..."):
                    answer = ask_groq(Groq(api_key=api_key), messages)
                st.markdown(answer)
                # Save both sides of the exchange.
                st.session_state.chat.append(("user", question))
                st.session_state.chat.append(("assistant", answer))
            except Exception as e:
                st.error(f"Something went wrong: {e}")


# ---------------------------------------------------------------------------
# 7. FOOTER
# ---------------------------------------------------------------------------
st.divider()
st.caption("© 2026 Mansoor Sarookh • YouTube • LinkedIn • GitHub • Kaggle")
