"""Gmail organiser web app: streamlit run app.py

This file holds what both pages share (Claude in the sidebar, Gmail sign-in); the pages are in app_pages/.
"""
import json
from pathlib import Path

import anthropic
import streamlit as st

from mail_organiser import CLAUDE_MODEL, forget_login, login, saved_login

HERE = Path(__file__).resolve().parent
CLIENT_FILE = HERE / "credentials.json"     # your Desktop-app OAuth client: no upload needed when it's here
TOKEN_FILE = HERE / "token.json"            # the remembered Google sign-in (git-ignored, readable only by you)
SETTINGS_FILE = HERE / "app_settings.json"  # app preferences (git-ignored)


def load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_auto_setting():
    SETTINGS_FILE.write_text(json.dumps({**load_settings(), "auto_organise": st.session_state.auto_organise}),
                             encoding="utf-8")


st.set_page_config(page_title="Gmail organiser", page_icon=":material/mail:", layout="wide")
st.session_state.setdefault("claude", None)
if "auto_organise" not in st.session_state:
    st.session_state.auto_organise = load_settings().get("auto_organise", True)

guide = st.Page("app_pages/guide.py", title="Guide", icon=":material/menu_book:",
                help="Step-by-step setup and how to use each page. Works before you sign in.")
auto_page = st.Page("app_pages/auto_organise.py", title="Auto organise", icon=":material/auto_awesome:",
                    default=True, help="Sorts the whole mailbox into ready-made categories using built-in rules, "
                                       "domain patterns and, if connected, Claude.")
page = st.navigation(
    [
        guide,
        auto_page,
        st.Page("app_pages/custom_labels.py", title="Custom labels", icon=":material/label:",
                help="Your own labels: find the senders and phrases that repeat most and label them, or type "
                     "your own label names and words."),
    ],
    position="top",
)

# ---------- Automation and Claude (optional), in the sidebar ----------
with st.sidebar:
    st.header(":material/bolt: Automation")
    st.toggle("Organise automatically when the app opens", key="auto_organise", on_change=save_auto_setting,
              help="After you sign in (or when the app opens and you're still signed in), Auto organise runs with "
                   "its default settings: inbox, labels applied. Labels are only added; nothing is deleted.")
    st.header(":material/smart_toy: Claude (optional)")
    st.caption(f"Without Claude, the built-in rules and domain patterns do the sorting. With Claude ({CLAUDE_MODEL}), "
               "senders the rules can't place are sent to Claude, as their address, display name and up to three "
               "subject lines (never the email body), and Claude picks their label.")
    if st.session_state.claude is None:
        how = st.segmented_control("Connect with", ["Claude sign-in", "API key"], default="Claude sign-in",
                                   key="claude_how")
        key = ""
        if how == "Claude sign-in":
            st.markdown("In a terminal, run `ant auth login` and approve in the browser "
                        "([install `ant`](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)). "
                        "Usage is billed to the Claude Console organization you pick.")
        elif how == "API key":
            key = st.text_input("Anthropic API key", type="password", key="claude_key",
                                help="Create one at platform.claude.com/keys/api-keys. Kept only for this session.")
        if st.button("Connect Claude", icon=":material/link:", disabled=how is None or (how == "API key" and not key)):
            try:
                client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
                client.models.retrieve(CLAUDE_MODEL)  # free check that the credential works
                st.session_state.claude = client
                st.session_state.pop("claude_key", None)  # don't keep the typed key around in the widget
                st.rerun()
            except anthropic.AuthenticationError:
                st.error("Claude rejected these credentials. Sign in again with `ant auth login`, or check the key.")
            except anthropic.APIConnectionError:
                st.error("Couldn't reach the Claude API. Check your internet connection.")
            except Exception as e:  # e.g. no credentials found at all
                if "Could not resolve authentication" in str(e):
                    st.error("No Claude sign-in found on this computer. Run `ant auth login` in a terminal, "
                             "or choose API key.")
                else:
                    st.error(f"Couldn't connect to Claude: {type(e).__name__}")
    else:
        st.success("Claude is connected.", icon=":material/check_circle:")
        if st.button("Disconnect Claude", icon=":material/link_off:"):
            st.session_state.claude = None
            st.rerun()

st.title("Gmail organiser", icon=":material/mail:")
if page.title == guide.title:  # the guide works without signing in
    page.run()
    st.stop()

# ---------- Gmail sign-in (shared by the organising pages) ----------
def sign_in(config, keep, save_client=False):
    """Google OAuth sign-in (opens a Google tab). With keep, the sign-in is remembered in token.json; with
    save_client, the client file is saved as credentials.json, but only once the sign-in has worked."""
    try:
        if not isinstance(config, dict):
            raise ValueError("this file isn't a Google OAuth client JSON")
        with st.spinner("A Google sign-in tab has opened in your browser. Approve access there…"):
            st.session_state.gmail = login(config, token_file=TOKEN_FILE if keep else None)
        if save_client:  # holds the OAuth client secret: readable by this user only, git-ignored
            CLIENT_FILE.touch(mode=0o600)
            CLIENT_FILE.chmod(0o600)
            CLIENT_FILE.write_text(json.dumps(config), encoding="utf-8")
        st.rerun()
    except ValueError as e:  # bad JSON or wrong client type: safe to show
        st.error(f"Sign-in failed: {e}")
    except Exception as e:
        hint = ("Nobody approved the sign-in within 5 minutes. If Google showed an error such as "
                "**deleted_client** or **invalid_client**, the OAuth client in your file no longer exists: create "
                "a new Desktop app client in Google Cloud and replace credentials.json.") \
            if "Timed out" in str(e) else "Check the file and that your address is a Google Cloud test user."
        st.error(f"Sign-in failed ({type(e).__name__}). {hint}")


if "gmail" not in st.session_state:  # signed in before on this computer? Then no Google step at all.
    remembered = saved_login(TOKEN_FILE)
    if remembered is not None:
        st.session_state.gmail = remembered

if "gmail" not in st.session_state:
    st.page_link(guide, label="New here? Read the step-by-step guide", icon=":material/menu_book:")
    keep = st.toggle("Keep me signed in on this computer", value=True, key="keep_signed_in",
                     help="Remembers the Google sign-in in token.json (readable only by you, never committed), so "
                          "next time the app signs in on its own. Sign out forgets it.")
    if st.session_state.auto_organise:
        st.info("After you sign in, Auto organise starts on its own. Switch this off under Automation in the "
                "sidebar.", icon=":material/bolt:")
    with st.expander("How to get a credentials file (one time, in Google Cloud)", expanded=not CLIENT_FILE.exists()):
        st.markdown(
            "In [Google Cloud Console](https://console.cloud.google.com/):\n"
            "1. Enable the **Gmail API**.\n"
            "2. **OAuth consent screen → Audience → Test users**: add the Gmail address you want to organise.\n"
            "3. **Credentials → Create credentials → OAuth client ID → Desktop app**, then **Download JSON**."
        )

    with st.container(border=True):
        st.markdown("**Option 1: Upload a credentials file**")
        uploaded = st.file_uploader("Credentials JSON from Google Cloud", type="json", max_upload_size=1)
        save_client = st.checkbox(
            "Save it as credentials.json for one-click sign-in next time"
            + (" (replaces the current one)" if CLIENT_FILE.exists() else ""),
            value=True, key="save_client", help="Saved only after the sign-in works, readable only by you, and "
                                                "never committed.")
        if st.button("Sign in with this file", type="primary", icon=":material/upload_file:", disabled=not uploaded):
            try:
                config = json.load(uploaded)
            except ValueError:
                st.error("That file isn't valid JSON. Download it again from Google Cloud.")
            else:
                sign_in(config, keep, save_client=save_client)

    if CLIENT_FILE.exists():
        with st.container(border=True):
            st.markdown("**Option 2: Use the saved credentials.json**")
            st.caption("The credentials file already in the app folder.")
            if st.button("Sign in with Google", icon=":material/login:"):
                try:
                    sign_in(json.loads(CLIENT_FILE.read_text(encoding="utf-8")), keep)
                except ValueError:
                    st.error("credentials.json in the app folder isn't valid JSON. Use Option 1 with a fresh file.")
    st.stop()

gmail = st.session_state.gmail
if "profile" not in st.session_state:
    st.session_state.profile = gmail.users().getProfile(userId="me").execute()
profile = st.session_state.profile

with st.container(horizontal=True, vertical_alignment="center"):
    st.success(f"Signed in as **{profile['emailAddress']}** · {profile['messagesTotal']:,} emails in the account",
               icon=":material/account_circle:")
    if st.button("Sign out", icon=":material/logout:", help="Also forgets the remembered sign-in on this computer."):
        forget_login(TOKEN_FILE)
        st.session_state.clear()
        st.rerun()

# Organise on its own: once each time the app is opened (a new browser session), if switched on.
if st.session_state.auto_organise and not st.session_state.get("auto_done"):
    st.session_state.auto_done = True
    st.session_state.auto_start = True
    if page.title != auto_page.title:
        st.switch_page(auto_page)

page.run()
