from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from aiosmtplib import SMTP
import os

SMTP_HOST = "poczta2602541.home.pl"
SMTP_PORT = 587
SMTP_USERNAME = "info@nantucket.com.pl"
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_FROM = "info@nantucket.com.pl"
FRONTEND_URL = "https://nantucket.com.pl"


async def send_activation_email(email: str, token: str):
    activation_link = f"{FRONTEND_URL}/activate?token={token}"
    login_link = f"{FRONTEND_URL}/login"

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = email
    message["Subject"] = "Activate your Nantucket account"

    # Dodaj te linie:
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="nantucket.com.pl")

    # Reszta bez zmian...
    message.set_content(f"""
Hello,

Thank you for creating an account on Nantucket.

To activate your account, please click the link below:
{activation_link}

After activation, you will be able to log in here:
{login_link}

This activation link is valid for a limited time.
If you did not create an account on Nantucket, please ignore this email.

Best regards,
Nantucket Team
""")

    smtp = SMTP(
        hostname=SMTP_HOST,
        port=SMTP_PORT,
        start_tls=True,
        timeout=10
    )
    try:
        await smtp.connect()
        print("SMTP: connected")

        await smtp.login(SMTP_USERNAME,SMTP_PASSWORD)
        print("SMTP: logged in")

        response = await smtp.send_message(message)
        print("SMTP: send_message response:", response)
    except Exception as e:
        print("smtp exception  ",e)

    await smtp.quit()
