"""Checks of the website's index.html. Run with: python -m pytest tests"""

import re
import subprocess
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

INDEX = Path(__file__).parent.parent / "index.html"
CV = INDEX.with_name("Arseni-Riabkov-CV.pdf")
LINKEDIN = "https://www.linkedin.com/in/arseni-riabkov/"
PHONE = re.compile(r"(?<!\d)(?:\+|\(?0)\d[\d\s()./-]{7,}\d")


@dataclass
class Page:
    html: str
    sections: list[str] = field(default_factory=list)
    text: str = ""
    links: list[dict[str, str]] = field(default_factory=list)
    images: list[dict[str, str]] = field(default_factory=list)
    videos: list[dict[str, str]] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)


class _Reader(HTMLParser):
    def __init__(self, page: Page):
        super().__init__()
        self.page = page
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        values = {name: value or "" for name, value in attrs}
        if tag == "body":
            self.in_body = True
        elif tag == "section":
            self.page.sections.append(values.get("id", ""))
        elif tag == "a":
            self.page.links.append(values)
        elif tag == "img":
            self.page.images.append(values)
        elif tag == "video":
            self.page.videos.append(values)
        elif tag == "meta":
            name = values.get("property") or values.get("name")
            if name:
                self.page.meta[name] = values.get("content", "")

    def handle_data(self, data):
        if self.in_body:
            self.page.text += data + " "


def load_page(path: Path = INDEX) -> Page:
    page = Page(path.read_text(encoding="utf-8"))
    _Reader(page).feed(page.html)
    page.text = " ".join(page.text.split())
    return page


def test_section_order():
    assert load_page().sections == ["experience", "projects", "skills", "education"]


def test_intro_has_the_two_facts():
    intro = load_page().text.split("Experience")[0]
    for fact in ("10+", "300+"):
        assert fact in intro
    assert "2×" not in intro


def test_linkedin_is_the_only_main_button():
    main = [a for a in load_page().links if "btn-primary" in a.get("class", "")]
    assert [a["href"] for a in main] == [LINKEDIN]


def test_no_contact_details_or_template_text():
    html = load_page().html  # comments included: they are public too
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+|mailto:|tel:", html)
    assert not PHONE.search(html)
    assert "hf.space" not in html and "Your Second Tool" not in html


def test_phone_pattern_finds_common_formats():
    for number in ("055-555-0100", "0555550100", "+1 555 010 0100", "+49 (0)555 0100", "(055) 5550100"):
        assert PHONE.search(number), number


def test_project_states_its_limits():
    text = load_page().text
    assert "not declare water safe" in text
    assert "lower scores for new wells" in text
    assert "1.5 mg/L" in text and "1.0 mg/L" in text


def test_current_course_is_not_shown_as_finished():
    assert "Working through IBM's RAG and Agentic AI certificate" in load_page().text


def test_project_pictures():
    assert [v["poster"] for v in load_page().videos] == ["images/agenthub-poster.jpg"]
    assert (INDEX.parent / "images" / "agenthub-poster.jpg").is_file()
    images = [i for i in load_page().images if "src" in i]  # the overlay's picture is filled in on click
    assert [i["src"] for i in images] == ["images/high_fluoride_map.png", "images/family_tree_connection.png"]
    for image in images:
        assert (INDEX.parent / image["src"]).is_file()
        assert image["alt"] and image["width"] and image["height"] and image["loading"] == "lazy"


def test_project_pictures_enlarge():
    html = load_page().html
    for src in ("images/high_fluoride_map.png", "images/family_tree_connection.png"):
        assert f'<a href="{src}" class="zoomable"' in html
    assert '<dialog class="lightbox"' in html and 'aria-label="Close"' in html


def test_projects_scroll_sideways():
    html = load_page().html
    assert re.search(r'class="carousel" role="region" aria-label="[^"]+" tabindex="0"', html)
    assert "scroll-snap-type: x mandatory" in html
    assert 'aria-label="Previous project"' in html and 'aria-label="Next project"' in html
    assert re.search(r'class="carousel-nav" hidden', html)  # shown only once the script runs


def agenthub_card() -> str:
    return re.search(r'<article [^>]*id="agenthub">.*?</article>', load_page().html, re.S)[0]


def test_agenthub_is_the_first_project_and_off_the_cv():
    first = re.search(r'<article class="project[^>]*>', load_page().html)[0]
    assert first == '<article class="project screen-only" id="agenthub">'


def test_agenthub_video():
    video = load_page().videos[0]
    for name in ("muted", "loop", "playsinline", "controls", "aria-label"):
        assert name in video, name
    assert "autoplay" not in video  # the script decides, so reduced motion is respected
    assert video["preload"] == "none"
    assert video["src"] == "videos/agenthub-demo.mp4"
    assert video["poster"] == "images/agenthub-poster.jpg"
    assert re.search(r"<video.*<figcaption>[^<]+</figcaption>", agenthub_card(), re.S)
    script = load_page().html.split("<script>", 1)[1]
    assert "IntersectionObserver" in script and "prefers-reduced-motion: reduce" in script
    # a visitor's own pause is kept: the video is then no longer watched
    assert 'addEventListener("pause"' in script and "watcher.unobserve(video)" in script
    # a pause in a hidden tab is the browser's, not the visitor's
    assert "document.hidden" in script
    # playing it again hands it back to the observer
    assert 'addEventListener("play", () => watcher.observe(video))' in script


def test_agenthub_links_and_files_resolve():
    card = agenthub_card()
    targets = re.findall(r'(?:href|src|poster)="([^"]+)"', card)
    assert "https://github.com/arsX13/agenthub" in targets
    assert '<a href="videos/agenthub-demo.mp4"' in card
    for target in targets:
        assert target.startswith("https://") or (INDEX.parent / target).is_file(), target


def test_agenthub_states_its_figures_and_limit():
    card = agenthub_card()
    for words in (
        "The program decides, not the model", "none of the 7 questions the documents don't cover got an answer that claimed to be backed",
        "18 of 28", "$0.04",
        "over 2,290 automated tests", "7 of 15",
    ):
        assert words in card, words


def test_projects_counter_matches_the_cards():
    html = load_page().html
    assert html.count('<article class="project') == 3
    assert "<span data-total>3</span>" in html


def test_family_tree_demo():
    page = load_page()
    assert "family-tree-demo/" in [a["href"] for a in page.links]
    assert (INDEX.parent / "family-tree-demo" / "index.html").is_file()
    assert (INDEX.parent / "family-tree-demo" / "data.enc.json").is_file()
    assert "Everyone in the demo is made up" in page.text
    assert "birch river samovar lantern" in page.text
    assert "anyone who has it can read the whole tree" in page.text  # its limit
    demo = (INDEX.parent / "family-tree-demo" / "index.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex' in demo


def test_family_tree_stays_off_the_cv():
    html = load_page().html
    assert '<article class="project screen-only" id="family-tree">' in html
    print_css = html.split("@media print", 1)[1]
    assert ".screen-only" in print_css


def test_company_named_once_and_no_repeated_skills():
    text = load_page().text
    assert text.count("DRS RADA Technologies") == 1
    skills = text.split("Skills", 1)[1].split("Education", 1)[0]
    assert skills.count("scikit-learn") == skills.count("TensorFlow") == 1


def test_visible_keyboard_focus():
    assert re.search(r":focus-visible \{\s*outline: 2px solid", load_page().html)


def test_link_preview():
    page = load_page()
    assert page.meta["og:title"] == "Arseni Riabkov, Data Scientist and Field Engineer"
    assert page.meta["og:url"] == "https://arsx13.github.io/"
    assert page.meta["og:image"] == "https://arsx13.github.io/images/high_fluoride_map.png"
    assert page.meta["og:description"] == page.meta["description"]
    assert page.meta["twitter:card"] == "summary_large_image"
    icon = re.search(r'rel="icon" href="([^"]+)"', page.html)[1]
    assert " " not in icon


def pdf_text(*options: str) -> str:
    """Text of the CV. Needs pdftotext, which Git Bash provides."""
    command = ["pdftotext", *options, "-enc", "UTF-8", str(CV), "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout.decode("utf-8")


def test_cv_button():
    assert CV.name in [a["href"] for a in load_page().links]


def test_cv_has_every_point_of_the_page():
    text = " ".join(pdf_text().split())
    html = re.sub(r'<article class="project screen-only".*?</article>', "", load_page().html, flags=re.S)
    points = re.findall(r"<li>(.*?)</li>", html) + re.findall(r"<h3>(.*?)</h3>", html)
    points += re.findall(r"<h4>([^<]*)", html)
    assert len(points) > 15
    for point in points:
        assert point.strip() in text, point


def test_cv_hides_contact_details():
    text = pdf_text()
    assert "linkedin.com/in/arseni-riabkov" in text
    assert "@" not in text and not PHONE.search(text)
    raw = CV.read_bytes()
    assert b"/Title" in raw  # the file properties are readable, not compressed
    assert b"file:" not in raw and b"/Author" not in raw and b"mailto" not in raw


def test_cv_has_two_pages_and_keeps_the_project_together():
    first, second, rest = pdf_text().split("\f")
    assert not rest.strip()
    assert "Predicting unsafe fluoride" in second and "Code on GitHub" in second


def test_radar_roles_newest_first():
    experience = load_page().text.split("Experience", 1)[1].split("Project", 1)[0]
    roles = [
        "Data Engineer Oct 2024 – Oct 2025",
        "Data Scientist May 2023 – Oct 2024",
        "Field Engineer Dec 2021 – May 2023",
    ]
    places = [experience.index(role) for role in roles]
    assert places == sorted(places)
    assert "Databricks" not in experience  # those pipelines ran on-premises


def test_cv_reads_in_order_for_scanning_software():
    text = " ".join(pdf_text("-raw").split())  # raw: the order stored in the file
    parts = [
        "Experience", "Jan 2026 – Present", "Freelance", "Dec 2021 – Oct 2025", "DRS RADA Technologies",
        "Nov 2017 – Aug 2021", "Earlier", "Project", "Predicting unsafe", "Skills", "Education",
        "2019 – 2024", "M.Sc.", "Currently",
    ]
    places = [text.index(part) for part in parts]
    assert places == sorted(places)
