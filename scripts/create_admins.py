"""
create_admins.py - create (or reset the password of) the admin accounts.

The admin e-mail addresses come from ROADSIGHT_ADMIN_EMAILS in backend/.env. Nobody else can become an
admin: not through the website, and not even if someone edits the database to say role=admin, because the
server also checks the allow-list on every request.

Run from the project root:
  python scripts/create_admins.py                    asks for one password per admin (recommended)
  python scripts/create_admins.py --same-password    asks once and uses it for both (works, but if the
                                                     password leaks, both admin accounts are open)
  python scripts/create_admins.py --show             you SEE what you type (use this if the hidden prompt
                                                     seems frozen: getpass shows nothing, not even stars;
                                                     close the window afterwards so nobody sees the screen)
Passwords: 10 to 128 characters. They are stored only as scrypt hashes.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import auth, config  # noqa: E402


SHOW = False


def read_secret(prompt):
    return input(prompt) if SHOW else getpass.getpass(prompt)


def ask(prompt):
    while True:
        a = read_secret(prompt)
        b = read_secret("  type it again: ")
        if a != b:
            print("  the two entries differ, try again")
        elif not (10 <= len(a) <= 128):
            print("  use 10 to 128 characters")
        else:
            return a


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--same-password", action="store_true")
    ap.add_argument("--show", action="store_true", help="show the password while typing")
    a = ap.parse_args()
    global SHOW
    SHOW = a.show
    if not SHOW:
        print("Typing is invisible here (no letters, no stars). Type the password, press Enter, then type it again.")
    emails = auth.ADMIN_EMAILS
    if not emails:
        raise SystemExit("No admin e-mails set. Add ROADSIGHT_ADMIN_EMAILS=first@x.com,second@x.com to backend/.env")
    auth.init_auth_tables()
    shared = ask("Password for ALL admins: ") if a.same_password else None
    for email in emails:
        pw = shared or ask(f"Password for {email}: ")
        auth.upsert_user(email, pw, role="admin", name="Admin")
        print(f"admin ready: {email}")
    print("\nAdmins log in on the admin page of the website. Done.")


if __name__ == "__main__":
    main()
