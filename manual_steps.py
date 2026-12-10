"""Step-by-step instructions (Egyptian Arabic) for jobs that must be submitted by hand."""

from pathlib import Path

SITES = {
    "linkedin.com": ("LinkedIn", "لينكد إن مينفعش يتقدم عليه أوتوماتيك"),
    "workable.com": ("Workable", "الفورم عليه CAPTCHA (اختبار إنك مش روبوت)"),
    "himalayas.app": ("Himalayas", "الموقع بيمنع البرامج، ولازم تفتحه بنفسك"),
    "jobicy.com": ("Jobicy", "الموقع بيمنع البرامج، ولازم تفتحه بنفسك"),
    "remotive.com": ("Remotive", "الموقع بيمنع البرامج، ولازم تفتحه بنفسك"),
    "lever.co": ("Lever", "الفورم عليه CAPTCHA"),
    "greenhouse.io": ("Greenhouse", "الفورم عليه CAPTCHA"),
    "ashbyhq.com": ("Ashby", "الفورم عليه CAPTCHA"),
}


def site_of(url):
    url = (url or "").lower()
    for domain, info in SITES.items():
        if domain in url:
            return info
    return ("موقع الشركة", "فورم الشركة لازم يتبعت بإيدك")


def kind_of(url):
    """captcha, linkedin or other: what makes this job need a human."""
    site, why = site_of(url)
    if site == "LinkedIn":
        return "linkedin"
    if "CAPTCHA" in why or site in ("Workable", "Lever", "Greenhouse", "Ashby"):
        return "captcha"
    return "other"


TAGS = {"captcha": "🔐 CAPTCHA", "linkedin": "LinkedIn", "other": "📝 فورم"}


def manual_steps(app, profile):
    site, why = site_of(app.get("job_url"))
    cv = profile["cv_path"]
    answers = "\n".join(f"   - {q}: {a}" for q, a in profile.get("standard_answers", {}).items())
    head = (f"{TAGS[kind_of(app.get('job_url'))]} · محتاج تقدّم بنفسك #{app['id']}\n"
            f"💼 {app['title']} · 🏢 {app['company']}\n"
            f"🌐 الموقع: {site}، وده محتاجك لأن {why}.\n\n")
    if site == "LinkedIn":
        steps = (
            f"1. افتح اللينك: {app['job_url']}\n"
            "2. دوس Easy Apply. لو الزرار مكتوب عليه Apply بس، هيوديك لموقع الشركة، كمل بالخطوات العادية تحت.\n"
            "3. راجع الإيميل والموبايل، وهتلاقيهم متسجلين.\n"
            f"4. لو طلب CV، اختار الملف: {Path(cv).name}\n"
            "5. لو فيه أسئلة، جاوب من الإجابات الجاهزة تحت.\n"
            "6. دوس Review وبعدين Submit application.\n"
            "7. ارجع هنا ودوس ✔️ I applied.")
    else:
        steps = (
            f"1. افتح اللينك: {app['job_url']}\n"
            "2. لو ظهرت رسالة الكوكيز، دوس Decline أو Reject.\n"
            "3. دوس Apply أو Apply now. لو فتحلك موقع تاني، ده موقع الشركة، كمل عليه.\n"
            f"4. املى البيانات:\n"
            f"   - First name: {profile['name'].split()[0]}\n"
            f"   - Last name: {' '.join(profile['name'].split()[1:])}\n"
            f"   - Email: {profile['email']}\n"
            f"   - Phone: {profile['phone']}\n"
            f"   - Location: {profile['location']}\n"
            f"   - LinkedIn: {profile['linkedin']}\n"
            f"   - Portfolio / Website: {profile['portfolio']}\n"
            f"5. ارفع الـ CV من الملف: {cv}\n"
            "6. خانة Cover letter: انسخ الجواب من الرسالة الجاية والزقه.\n"
            "7. الأسئلة الإضافية جاوب من الإجابات الجاهزة تحت. ولو فيه سؤال مش موجود، ابعتهولي.\n"
            "8. أسئلة التنوع (Gender وغيرها): اختار Prefer not to say.\n"
            "9. حل الـ CAPTCHA لو ظهرت، ودوس Submit.\n"
            "10. لما تشوف رسالة Thank you، ارجع هنا ودوس ✔️ I applied.")
    return head + steps + f"\n\n📋 الإجابات الجاهزة:\n{answers}"
