"""
منفّذ الفصول.

دلوقتي ده نسخة تجريبية (محاكاة) عشان نجرّب باقي النظام: الفصول المجانية،
الكود، الدفع، والبوت. في المرحلة الجاية هنستبدله بسكريبت Playwright
اللي بيقرا steps.json ويدخل الموقعين فعلاً.
"""
import time

TOTAL_CHAPTERS = 10  # عدد فصول تجريبي


class NoMoreChapters(Exception):
    """مفيش فصول تانية."""


def run_chapter(site_username, chapter_no):
    if chapter_no > TOTAL_CHAPTERS:
        raise NoMoreChapters()
    time.sleep(1)  # محاكاة وقت التنفيذ
    return f"تم حل الفصل {chapter_no}"
