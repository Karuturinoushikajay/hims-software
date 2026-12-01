"""Pluggable one-time-code delivery for the patient portal."""

from __future__ import annotations

import logging

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger("hims.portal")


class ConsoleOtpSender:
    """Dev sender. The code is written to the log only when DEBUG is on."""

    def send(self, *, mobile: str, code: str, facility_code: str) -> None:
        if settings.DEBUG:
            logger.info(
                "portal_otp facility=%s mobile=%s code=%s",
                facility_code,
                mobile,
                code,
            )
        else:
            logger.info(
                "portal_otp facility=%s mobile=%s dispatched",
                facility_code,
                mobile,
            )


class MemoryOtpSender:
    """Test sender. Holds codes in process memory; never use it in production."""

    messages: list[dict] = []

    def send(self, *, mobile: str, code: str, facility_code: str) -> None:
        type(self).messages.append(
            {"mobile": mobile, "code": code, "facility_code": facility_code}
        )


def get_sender():
    path = getattr(settings, "PORTAL_OTP_SENDER", "apps.portal.otp.ConsoleOtpSender")
    return import_string(path)()
