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


async def execute_send(message: EmailMessage):
    smtp = SMTP(
        hostname=SMTP_HOST,
        port=SMTP_PORT,
        start_tls=True,
        timeout=10
    )
    try:
        await smtp.connect()
        await smtp.login(SMTP_USERNAME, SMTP_PASSWORD)
        await smtp.send_message(message)

    except Exception as e:
        print("smtp exception  ", e)

    await smtp.quit()


async def send_activation_email(email: str, token: str):
    activation_link = f"{FRONTEND_URL}/api/activate?token={token}"
    login_link = f"{FRONTEND_URL}"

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

    await execute_send(message)

async def send_reset_password_email(email: str, token: str):
    reset_password_link = f"{FRONTEND_URL}/reset_password?token={token}"
    login_link = f"{FRONTEND_URL}"

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = email
    message["Subject"] = "Reset your Nantucket account password"

    # Dodaj te linie:
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="nantucket.com.pl")

    # Reszta bez zmian...
    message.set_content(f"""
Hello,

To reset your account passsword, please click the link below:
{reset_password_link}

After password reset, you will be able to log in here:
{login_link}

This activation link is valid for 15 minutes.
If you did not request a password reset, please check your account.\nIf you suspect that someone is trying to break into your account, please contact us.

Best regards,
Nantucket Team
""")

    await execute_send(message)

async def send_email_to_nantucket(emailTo: str,emailFrom: str, topic: str,messageBody: str):

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = emailTo
    message["Subject"] = topic

    # Dodaj te linie:
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain="nantucket.com.pl")

    messageText = f"Email from:  {emailFrom} \n\n\n{messageBody}"
    # Reszta bez zmian...
    message.set_content(messageText)

    await execute_send(message)