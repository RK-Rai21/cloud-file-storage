
import streamlit as st
from supabase import create_client, ClientOptions
import uuid

# ==================================================
# CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="Cloud File Storage",
    page_icon="☁️",
    layout="wide"
)

BUCKET = "user-files"
REDIRECT_URL = "http://localhost:8501"

st.title("☁️ Cloud File Storage")
st.write("Upload, manage and download your files securely.")

# ==================================================
# SUPABASE CONNECTION
# ==================================================

if "supabase_client" not in st.session_state:

    try:
        options = ClientOptions(
            flow_type="implicit"
        )

        st.session_state.supabase_client = create_client(
            st.secrets["SUPABASE_URL"],
            st.secrets["SUPABASE_KEY"],
            options=options
        )

    except Exception as e:
        st.error(f"Supabase connection failed: {e}")
        st.stop()

supabase = st.session_state.supabase_client

# ==================================================
# GOOGLE OAUTH CALLBACK
# ==================================================

# Supabase implicit flow returns tokens in the URL fragment.
# JavaScript moves them into query parameters so Python can read them.

st.html(
    """
    <script>
    (() => {
        const currentUrl = new URL(window.location.href);
        const fragment = new URLSearchParams(
            window.location.hash.substring(1)
        );

        const accessToken = fragment.get("access_token");
        const refreshToken = fragment.get("refresh_token");
        const errorDescription = fragment.get("error_description");

        if (accessToken && refreshToken) {
            currentUrl.hash = "";

            currentUrl.searchParams.set(
                "oauth_access_token", accessToken
            );

            currentUrl.searchParams.set(
                "oauth_refresh_token", refreshToken
            );

            window.location.replace(currentUrl.toString());
        }

        else if (errorDescription) {
            currentUrl.hash = "";

            currentUrl.searchParams.set(
                "oauth_error", errorDescription
            );

            window.location.replace(currentUrl.toString());
        }
    })();
    </script>
    """,
    unsafe_allow_javascript=True
)

# ==================================================
# PROCESS LOGIN RESPONSE
# ==================================================

oauth_error = st.query_params.get("oauth_error")

if oauth_error:
    st.error(f"Google login failed: {oauth_error}")
    st.stop()

access_token = st.query_params.get("oauth_access_token")
refresh_token = st.query_params.get("oauth_refresh_token")

if access_token and refresh_token:

    try:
        auth_response = supabase.auth.set_session(
            access_token,
            refresh_token
        )

        if not auth_response.session:
            raise Exception("Supabase did not return a valid session.")

        st.session_state.logged_in = True

        # Remove temporary tokens from the address bar.
        st.query_params.clear()

        st.rerun()

    except Exception as e:
        st.error(f"Login session failed: {e}")
        st.stop()

# ==================================================
# LOGIN STATE
# ==================================================

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

# ==================================================
# GOOGLE LOGIN PAGE
# ==================================================

if not st.session_state.logged_in:

    st.subheader("Welcome to Cloud File Storage")

    st.write(
        "Sign in with your Google account to access your files."
    )

    try:
        oauth_response = supabase.auth.sign_in_with_oauth({
            "provider": "google",
            "options": {
                "redirect_to": REDIRECT_URL
            }
        })

        st.link_button(
            "🔐 Continue with Google",
            oauth_response.url,
            use_container_width=True
        )

    except Exception as e:
        st.error(f"Unable to start Google login: {e}")

    st.stop()

# ==================================================
# VERIFY USER SESSION
# ==================================================

try:
    user_response = supabase.auth.get_user()
    user = user_response.user

    if not user:
        raise Exception("User authentication failed.")

    user_id = user.id

except Exception as e:

    st.session_state.logged_in = False

    try:
        supabase.auth.sign_out()
    except Exception:
        pass

    st.error(f"Session error: {e}")
    st.rerun()

# ==================================================
# USER DASHBOARD
# ==================================================

col1, col2 = st.columns([4, 1])

with col1:
    st.success(f"Logged in as: {user.email}")

with col2:

    if st.button("Logout", use_container_width=True):

        try:
            supabase.auth.sign_out()
        except Exception:
            pass

        st.session_state.logged_in = False
        st.query_params.clear()
        st.rerun()

st.divider()

# ==================================================
# UPLOAD FILE
# ==================================================

st.subheader("📤 Upload a File")

uploaded_file = st.file_uploader(
    "Choose a file (maximum 50 MB)",
    max_upload_size=50
)

if uploaded_file:

    st.write(f"Selected: **{uploaded_file.name}**")

    if st.button("Upload File", type="primary"):

        try:
            file_data = uploaded_file.getvalue()

            unique_name = f"{uuid.uuid4()}_{uploaded_file.name}"
            file_path = f"{user_id}/{unique_name}"

            # Upload to private Supabase Storage bucket.
            supabase.storage.from_(BUCKET).upload(
                path=file_path,
                file=file_data,
                file_options={
                    "content-type": uploaded_file.type
                    or "application/octet-stream",
                    "upsert": "false"
                }
            )

            # Save file metadata.
            supabase.table("files").insert({
                "user_id": user_id,
                "file_name": uploaded_file.name,
                "file_path": file_path,
                "file_size": len(file_data),
                "content_type": uploaded_file.type
            }).execute()

            st.success("File uploaded successfully!")
            st.rerun()

        except Exception as e:
            st.error(f"Upload failed: {e}")

st.divider()

# ==================================================
# STORED FILES
# ==================================================

st.subheader("📁 Your Stored Files")

try:

    response = (
        supabase.table("files")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )

    files = response.data

    if not files:
        st.info("No files uploaded yet. Upload your first file!")

    for file in files:

        col1, col2, col3 = st.columns([3, 1, 1])

        with col1:

            st.write(f"📄 **{file['file_name']}**")

            size = file.get("file_size") or 0

            if size >= 1024 * 1024:
                size_text = f"{size / (1024 * 1024):.2f} MB"
            else:
                size_text = f"{size / 1024:.2f} KB"

            st.caption(f"Size: {size_text}")

        with col2:

            try:
                download_data = (
                    supabase.storage
                    .from_(BUCKET)
                    .download(file["file_path"])
                )

                st.download_button(
                    "⬇ Download",
                    data=download_data,
                    file_name=file["file_name"],
                    key=f"download_{file['id']}",
                    use_container_width=True
                )

            except Exception as e:
                st.error(f"Download failed: {e}")

        with col3:

            if st.button(
                "🗑 Delete",
                key=f"delete_{file['id']}",
                use_container_width=True
            ):

                try:
                    supabase.storage.from_(BUCKET).remove(
                        [file["file_path"]]
                    )

                    supabase.table("files").delete().eq(
                        "id", file["id"]
                    ).eq(
                        "user_id", user_id
                    ).execute()

                    st.success("File deleted successfully!")
                    st.rerun()

                except Exception as e:
                    st.error(f"Delete failed: {e}")

except Exception as e:
    st.error(f"Could not load files: {e}")

# ==================================================
# FOOTER
# ==================================================

st.divider()

st.caption(
    "Cloud File Storage | Python • Streamlit • Supabase"
)
