#!/usr/bin/env python3
"""BigDataCloud — Phone & Email Verification Sample
Run: python samples/verification.py
Requires: BIGDATACLOUD_API_KEY environment variable
"""
from bigdatacloud import BigDataCloudClient

client = BigDataCloudClient.from_environment()

print("=== Phone Validation ===")
phone = client.verification.validate_phone("+61412345678", "AU")
print(f"Valid:         {phone.is_valid}")
print(f"E.164:         {phone.e164_format}")
print(f"International: {phone.international_format}")
print(f"National:      {phone.national_format}")
print(f"Line Type:     {phone.line_type}")
print(f"Location:      {phone.location}")
print(f"Country:       {phone.country.name} ({phone.country.iso_alpha2})")

print("\n=== Phone Validation (invalid number) ===")
# A number that parses but is not a real number — API returns isValid: false
invalid = client.verification.validate_phone("+61199999999", "AU")
print(f"Valid:     {invalid.is_valid}")
print(f"E.164:     {invalid.e164_format}")
print(f"Line Type: {invalid.line_type}")

print("\n=== Phone Validation (unparseable — no country context) ===")
# Completely unparseable input with no country hint — API returns 400
try:
    client.verification.validate_phone("1234")
except Exception as e:
    print(f"Correctly raised: {e}")

print("\n=== Phone Validation by IP ===")
by_ip = client.verification.validate_phone_by_ip("+442012345678")
print(f"Valid:     {by_ip.is_valid}")
print(f"E.164:     {by_ip.e164_format}")
print(f"Line Type: {by_ip.line_type}")
print(f"Country:   {by_ip.country.name}")

print("\n=== Email Verification ===")
email = client.verification.verify_email("user@bigdatacloud.com")
print(f"Input:          {email.input_data}")
print(f"Valid:          {email.is_valid}")
print(f"Syntax Valid:   {email.is_syntax_valid}")
print(f"Mail Server:    {email.is_mail_server_defined}")
print(f"Spammer Domain: {email.is_known_spammer_domain}")
print(f"Disposable:     {email.is_disposable}")

print("\n=== Email Verification (disposable) ===")
disposable = client.verification.verify_email("test@mailinator.com")
print(f"Valid:      {disposable.is_valid}")
print(f"Disposable: {disposable.is_disposable}")
