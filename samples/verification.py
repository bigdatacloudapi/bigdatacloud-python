#!/usr/bin/env python3
"""Phone and email verification sample. Covers every method in the group.

Run: python samples/verification.py
Requires: BIGDATACLOUD_API_KEY
"""

from bigdatacloud import (
    EXAMPLE_EMAIL,
    EXAMPLE_IP,
    EXAMPLE_PHONE,
    EXAMPLE_PHONE_BY_IP,
    EXAMPLE_PHONE_COUNTRY,
    BigDataCloudClient,
)

client = BigDataCloudClient.from_environment()

print("=== Phone ===")
phone = client.verification.validate_phone(EXAMPLE_PHONE, EXAMPLE_PHONE_COUNTRY)
print(phone.is_valid, phone.e164_format, phone.line_type)
if phone.country:
    print(phone.country.iso_alpha2, phone.country.name)

print("\n=== Phone by IP ===")
by_ip = client.verification.validate_phone_by_ip(EXAMPLE_PHONE_BY_IP, EXAMPLE_IP)
print(by_ip.is_valid, by_ip.international_format, by_ip.location)

print("\n=== Email ===")
email = client.verification.verify_email(EXAMPLE_EMAIL)
print(email.is_valid, email.is_syntax_valid, email.is_disposable, email.is_mail_server_defined)

client.close()
