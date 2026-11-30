import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from datetime import datetime
from io import BytesIO
from collections import Counter
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory
import av
from faster_whisper import WhisperModel
from faster_whisper import audio as whisper_audio
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Bundled resources are read-only in an installed executable; user settings stay
# in LocalAppData so updates never overwrite the local Hugging Face token.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA_HOME = Path(os.environ.get("APP_DATA_DIR", os.environ.get("LOCALAPPDATA", str(Path.home()))))
DATA_ROOT = DATA_HOME / "HwaseongAICallMeetingAssistant"
DATA_ROOT.mkdir(parents=True, exist_ok=True)
DIST = ROOT / "dist"
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".mp4"}
MAX_FILE_SIZE = 500 * 1024 * 1024
STOP_WORDS = {
    "그리고", "그래서", "그런데", "저희", "제가", "그냥", "정말", "너무", "같은",
    "관련", "때문", "대한", "이렇게", "저렇게", "합니다", "했습니다", "있습니다",
    "주세요", "되나요", "것입니다", "어떻게", "아니요", "네네", "있는데",
}
FINDING_RULES = (
    # 공백·조사 차이는 findings()에서 제거한 뒤 비교한다. STT가 일부 음절을
    # 완전히 바꾸어 인식한 경우까지 추정하지 않으며, 원 음성을 함께 검토해야 한다.
    ("욕설·모욕 표현", (
        "씨발", "시발", "씨바", "시바", "씨팔", "개새끼", "개새", "개같",
        "병신", "븅신", "등신", "지랄", "좆", "존나", "엿먹", "꺼져", "닥쳐",
        "미친놈", "미친년", "또라이", "도라이", "개판", "호로", "후레자식",
        "새끼야", "새끼들", "새끼가", "새끼를", "애새끼", "개소리", "개소",
        "씨부리", "젖만한", "젓만한", "좃만한", "좆만한", "시발년", "시발련",
    )),
    ("성적 발언 의심", (
        # 단어 하나(예: '벗어', '만져')만으로는 분류하지 않는다.
        # 명시적 성적 표현 또는 성적 행동이 결합된 문구만 원음 검토 대상으로 표시한다.
        "섹스", "성관계", "성매매", "매춘", "조건만남", "야동", "음란물", "성희롱", "성추행", "강간", "성폭행", "자위",
        "옷벗어", "몸벗어", "다벗어", "벗고자", "벗어봐", "만져줘", "만져봐", "가슴만져", "엉덩이만져",
        "같이자", "호텔가자", "모텔가자", "키스해",
    )),
    ("위협성 표현", ("가만두지", "찾아가", "두고 보", "죽", "해코지")),
    ("법적 조치 언급", ("고소", "소송", "신고하", "법적")),
    ("반복 민원", ("몇 번", "계속", "지난번", "또 말씀", "반복")),
    ("격앙·폭언 의심", ("답답", "말이 안", "화가", "엉망", "최악", "어이없", "장난하", "황당")),
)
PROFANITY_HOTWORDS = "씨발 시발 씨발년 씨발련 좆 좆만한 개새끼 새끼야 병신 지랄 개소리 또라이 씨부리"
REVIEW_CORRECTIONS = (
    ("젖만한", "좆만한"), ("젓만한", "좆만한"), ("좃만한", "좆만한"),
    ("시발려", "씨발년아"), ("시발련", "씨발년"), ("개소를", "개소리를"),
    ("도라이", "또라이"), ("시부리", "씨부리다"),
)
REQUEST_MARKERS = ("요청", "해주세요", "해 주세요", "바랍니다", "처리", "확인", "조치", "결정", "의결", "합의", "추진", "담당", "검토하기", "후속")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE
model = None
diarizer = None
_dll_directories = []
analysis_jobs = {}
analysis_jobs_lock = threading.Lock()


def ffmpeg_path():
    """Return the bundled Windows binary or the host's FFmpeg executable."""
    bundled = ROOT / "ffmpeg-bin" / "ffmpeg.exe"
    if bundled.exists():
        return str(bundled)
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    raise FileNotFoundError("FFmpeg를 찾을 수 없습니다. 서버에 FFmpeg를 설치해 주세요.")

# PyAV 19 removed the metadata_errors argument that faster-whisper 1.2.1 passes.
# Keep the compatibility fix local to this application rather than modifying packages.
_av_open = av.open


def compatible_av_open(*args, **kwargs):
    kwargs.pop("metadata_errors", None)
    return _av_open(*args, **kwargs)


whisper_audio.av.open = compatible_av_open


def timestamp(seconds):
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def load_model():
    global model
    if model is None:
        model = WhisperModel("small", device="cpu", compute_type="int8")
    return model


def hf_token():
    """Read a local, untracked token file so the token is never sent in chat or stored in source."""
    token = os.environ.get("HF_TOKEN")
    if token:
        return token.strip()
    env_file = DATA_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("HF_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"')
    return None


def load_diarizer():
    global diarizer
    if diarizer is not None:
        return diarizer
    token = hf_token()
    if not token:
        return None
    ffmpeg_bin = ROOT / "ffmpeg-bin"
    if os.name == "nt" and ffmpeg_bin.exists() and not _dll_directories:
        _dll_directories.append(os.add_dll_directory(str(ffmpeg_bin)))
    from pyannote.audio import Pipeline
    diarizer = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-community-1", token=token
    )
    return diarizer


def assign_speakers(rows, audio_path):
    pipeline = load_diarizer()
    if pipeline is None:
        return rows
    # TorchCodec may return a few samples short for compressed MP3 chunks on Windows.
    # Normalizing to PCM WAV makes diarization deterministic without changing STT input.
    ffmpeg = ffmpeg_path()
    wav_path = f"{audio_path}.diarization.wav"
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", audio_path, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_path],
            check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        output = pipeline(wav_path)
    finally:
        if os.path.exists(wav_path):
            os.unlink(wav_path)
    turns = [(turn.start, turn.end, speaker) for turn, speaker in output.speaker_diarization]
    names = {}
    for row in rows:
        overlaps = [(max(0, min(row["end"], end) - max(row["start"], start)), speaker) for start, end, speaker in turns]
        _, speaker = max(overlaps, default=(0, None))
        if speaker:
            if speaker not in names:
                names[speaker] = f"화자 {len(names) + 1}"
            row["speaker"] = names[speaker]
        else:
            row["speaker"] = "화자 미분리"
    return rows


def merge_turns(rows, max_gap=1.6, max_duration=22):
    """Combine adjacent STT chunks from the same diarized speaker into reviewable turns."""
    if not rows:
        return rows
    merged = [rows[0].copy()]
    for row in rows[1:]:
        previous = merged[-1]
        same_speaker = row.get("speaker") == previous.get("speaker")
        gap = row["start"] - previous["end"]
        duration = row["end"] - previous["start"]
        if same_speaker and gap <= max_gap and duration <= max_duration:
            previous["text"] = f"{previous['text']} {row['text']}".strip()
            previous["end"] = row["end"]
        else:
            merged.append(row.copy())
    return merged


def keywords(text):
    tokens = re.findall(r"[가-힣]{2,}", text)
    counts = Counter(token for token in tokens if token not in STOP_WORDS)
    return [token for token, _ in counts.most_common(9)]


def findings(rows):
    matches = []
    for row in rows:
        normalized = row["text"].replace(" ", "")
        for label, terms in FINDING_RULES:
            if any(term.replace(" ", "") in normalized for term in terms):
                corrections = [f"{heard} → {candidate}" for heard, candidate in REVIEW_CORRECTIONS if heard in normalized]
                matches.append({**row, "label": label, "corrections": corrections})
                break
    return matches


def requests(rows):
    """Extract call requests as well as meeting decisions and follow-up actions."""
    return [row["text"] for row in rows if any(marker in row["text"] for marker in REQUEST_MARKERS)][:5]


def summary(rows, key_terms):
    sentences = [row["text"] for row in rows if len(row["text"]) > 12]
    if not sentences:
        return "인식된 음성이 없습니다."
    scored = []
    for index, sentence in enumerate(sentences):
        score = sum(term in sentence for term in key_terms) + (1 if any(m in sentence for m in REQUEST_MARKERS) else 0)
        scored.append((score, index, sentence))
    selected = sorted(scored, key=lambda item: (-item[0], item[1]))[:3]
    return " ".join(sentence for _, _, sentence in sorted(selected, key=lambda item: item[1]))


def title_from_transcript(rows, key_terms):
    """Create a descriptive draft title from recognized content, never from a file name."""
    if len(key_terms) >= 2:
        return f"{key_terms[0]}·{key_terms[1]} 관련 통화"
    if key_terms:
        return f"{key_terms[0]} 관련 통화"
    return "전사 내용 검토 필요"


def shade(cell, color):
    cell_properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color)
    cell_properties.append(shading)


def set_cell(cell, text, bold=False, color=None):
    cell.text = ""
    run = cell.paragraphs[0].add_run(str(text))
    run.bold = bold
    run.font.name = "맑은 고딕"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    run.font.size = Pt(9)
    if color:
        run.font.color.rgb = RGBColor(*color)


def build_report(payload):
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)
    normal = document.styles["Normal"]
    normal.font.name = "맑은 고딕"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    normal.font.size = Pt(10)

    header = section.header.paragraphs[0]
    header.text = "화성시 AI 통화비서  |  통화 분석 보고서"
    header.runs[0].font.color.rgb = RGBColor(34, 113, 209)
    header.runs[0].font.size = Pt(9)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("AI 통화 분석 보고서")
    run.bold = True
    run.font.name = "맑은 고딕"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    run.font.size = Pt(24)
    run.font.color.rgb = RGBColor(18, 61, 115)
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run(f"생성일시  {datetime.now().strftime('%Y.%m.%d %H:%M')}").font.color.rgb = RGBColor(110, 125, 140)

    document.add_paragraph("")
    headline = document.add_paragraph()
    headline_run = headline.add_run(payload.get("title", "통화 분석 결과"))
    headline_run.bold = True
    headline_run.font.size = Pt(17)
    headline_run.font.color.rgb = RGBColor(28, 74, 127)

    overview = document.add_table(rows=1, cols=3)
    overview.alignment = WD_TABLE_ALIGNMENT.CENTER
    overview.style = "Table Grid"
    values = [("통화 길이", payload.get("duration", "-")), ("화자 수", len({row.get("speaker") for row in payload.get("transcript", []) if row.get("speaker") != "화자 미분리"}) or "미분리"), ("검토 표현", f"{len(payload.get('findings', []))}건")]
    for cell, (label, value) in zip(overview.rows[0].cells, values):
        shade(cell, "EAF4FF")
        set_cell(cell, f"{label}\n{value}", bold=True, color=(31, 83, 137))
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading("1. AI 통화 요약", level=1)
    summary = document.add_paragraph(payload.get("summary", "요약이 없습니다."))
    summary.paragraph_format.space_after = Pt(8)

    document.add_heading("2. 민원 요청사항", level=1)
    requests_list = payload.get("requests") or ["별도로 추출된 요청사항이 없습니다."]
    for item in requests_list:
        document.add_paragraph(item, style="List Bullet")

    findings_list = payload.get("findings", [])
    document.add_heading("3. 특이표현 검토", level=1)
    guide = document.add_paragraph("검토 기준: 욕설·모욕 표현, 성적 발언 의심, 위협성 표현, 법적 조치 언급, 반복 민원, 격앙·폭언 의심")
    guide.runs[0].italic = True
    guide.runs[0].font.color.rgb = RGBColor(110, 125, 140)
    finding_table = document.add_table(rows=1, cols=4)
    finding_table.style = "Table Grid"
    finding_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, label in zip(finding_table.rows[0].cells, ["시간", "화자", "유형", "검토 발언"]):
        shade(cell, "123D73")
        set_cell(cell, label, bold=True, color=(255, 255, 255))
    if findings_list:
        for item in findings_list:
            cells = finding_table.add_row().cells
            set_cell(cells[0], item.get("time", "-"))
            set_cell(cells[1], item.get("speaker", "화자 미분리"), bold=True, color=(40, 112, 181))
            set_cell(cells[2], item.get("label", "검토 표현"), bold=True, color=(191, 78, 56))
            set_cell(cells[3], item.get("text", ""))
    else:
        cells = finding_table.add_row().cells
        set_cell(cells[0], "-")
        set_cell(cells[1], "-")
        set_cell(cells[2], "없음")
        set_cell(cells[3], "규칙 기반 분석에서 검토 표현이 발견되지 않았습니다.")

    labels = ["욕설·모욕", "성적 발언", "위협성", "법적 조치", "반복 민원", "격앙 표현"]
    rule_labels = ["욕설·모욕 표현", "성적 발언 의심", "위협성 표현", "법적 조치 언급", "반복 민원", "격앙·폭언 의심"]
    counts = [sum(item.get("label") == label for item in findings_list) for label in rule_labels]
    chart_handle, chart_name = tempfile.mkstemp(suffix=".png")
    os.close(chart_handle)
    chart_file = Path(chart_name)
    try:
        plt.rcParams["font.family"] = "Malgun Gothic"
        plt.rcParams["axes.unicode_minus"] = False
        figure, axis = plt.subplots(figsize=(6.5, 2.5))
        bars = axis.bar(labels, counts, color="#2878C7", width=0.58)
        axis.set_ylim(0, max(1, max(counts) + 1))
        axis.set_ylabel("건수")
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", alpha=0.18)
        for bar, count in zip(bars, counts):
            axis.text(bar.get_x() + bar.get_width() / 2, count + 0.05, str(count), ha="center", color="#123D73", fontweight="bold")
        figure.tight_layout()
        figure.savefig(chart_file, dpi=180, transparent=False)
        plt.close(figure)
        document.add_picture(str(chart_file), width=Inches(6.4))
    finally:
        if chart_file.exists():
            chart_file.unlink()

    document.add_page_break()
    document.add_heading("4. 통화 전문", level=1)
    transcript_table = document.add_table(rows=1, cols=3)
    transcript_table.style = "Table Grid"
    transcript_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, label in zip(transcript_table.rows[0].cells, ["시간", "화자", "발언"]):
        shade(cell, "123D73")
        set_cell(cell, label, bold=True, color=(255, 255, 255))
    for row in payload.get("transcript", []):
        cells = transcript_table.add_row().cells
        set_cell(cells[0], row.get("time", "-"))
        set_cell(cells[1], row.get("speaker", "화자 미분리"), bold=True, color=(40, 112, 181))
        set_cell(cells[2], row.get("text", ""))

    document.add_paragraph("※ AI 분석 결과는 담당자의 원문 녹취 검토를 거쳐 민원 대응 자료로 활용해야 합니다.").runs[0].font.color.rgb = RGBColor(105, 115, 125)
    stream = BytesIO()
    document.save(stream)
    stream.seek(0)
    return stream


def build_hwp_report(payload):
    """Create a native HWP report directly, without the unreliable DOCX import path."""
    hwp_handle, hwp_name = tempfile.mkstemp(suffix=".hwp")
    os.close(hwp_handle)
    hwp = None
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        # 열린 사용자의 한글 문서를 재사용하거나 닫지 않도록 보고서 전용 인스턴스를 만든다.
        hwp = win32com.client.DispatchEx("HWPFrame.HwpObject")
        hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        hwp.XHwpWindows.Item(0).Visible = False

        def write_text(value):
            hwp.HAction.GetDefault("InsertText", hwp.HParameterSet.HInsertText.HSet)
            hwp.HParameterSet.HInsertText.Text = value
            hwp.HAction.Execute("InsertText", hwp.HParameterSet.HInsertText.HSet)

        transcript = payload.get("transcript", [])
        speaker_count = len({row.get("speaker") for row in transcript if row.get("speaker") != "화자 미분리"}) or "미분리"
        report_lines = [
            "화성시 AI 통화 분석 보고서",
            "=" * 42,
            f"생성일시: {datetime.now().strftime('%Y.%m.%d %H:%M')}",
            f"통화 길이: {payload.get('duration', '-')}",
            f"화자 수: {speaker_count}",
            f"검토 표현: {len(payload.get('findings', []))}건",
            "",
            "1. AI 통화 요약",
            payload.get("summary", "요약 정보가 없습니다."),
            "",
            "2. 민원 요청사항",
        ]
        report_lines.extend(f"• {item}" for item in (payload.get("requests") or ["별도로 추출된 요청사항이 없습니다."]))
        report_lines.extend(["", "3. 특이표현 검토", "검토 기준: 욕설·모욕, 성적 발언, 위협성 표현, 법적 조치 언급, 반복 민원, 격앙·폭언"])
        if payload.get("findings"):
            report_lines.extend(f"[{item.get('time', '-')} · {item.get('speaker', '화자 미분리')}] {item.get('label', '검토 표현')} | {item.get('text', '')}" for item in payload["findings"])
        else:
            report_lines.append("검토 표현이 발견되지 않았습니다.")
        report_lines.extend(["", "4. 통화 전문"])
        report_lines.extend(f"[{row.get('time', '-')}] {row.get('speaker', '화자 미분리')}: {row.get('text', '')}" for row in transcript)
        report_lines.extend(["", "※ AI 분석 결과는 담당자의 원문 녹취 검토를 거쳐 민원 대응 자료로 활용해야 합니다."])
        write_text("\r\n".join(report_lines))
        hwp.SaveAs(hwp_name, "HWP", "")
        if not os.path.exists(hwp_name) or os.path.getsize(hwp_name) == 0:
            raise RuntimeError("한글 파일로 저장하지 못했습니다.")
        result = BytesIO(Path(hwp_name).read_bytes())
        result.seek(0)
        return result
    finally:
        if hwp is not None:
            hwp.Quit()
        for temporary_file in (hwp_name,):
            if os.path.exists(temporary_file):
                try:
                    os.unlink(temporary_file)
                except PermissionError:
                    # Hancom can retain a short-lived file handle after Quit.
                    pass
        try:
            pythoncom.CoUninitialize()
        except UnboundLocalError:
            pass


def build_hwpx_report(payload):
    """Build a native Hancom HWPX report without desktop-office automation."""
    from pyhwpxlib import HwpxBuilder

    handle, filename = tempfile.mkstemp(suffix=".hwpx")
    os.close(handle)
    try:
        document = HwpxBuilder(table_preset="corporate")
        document.add_header("화성시 AI 통화비서  |  분석 브리핑")
        document.add_footer("내부 검토용 · 원음 녹취와 대조 후 민원 대응 자료로 활용")
        document.add_page_number()
        document.add_heading("화성시 AI 통화·회의 분석 보고서", level=1)
        document.add_paragraph(f"생성일시  {datetime.now().strftime('%Y.%m.%d %H:%M')}", text_color="#637B94", alignment="CENTER")
        transcript = payload.get("transcript", [])
        speakers = len({row.get("speaker") for row in transcript if row.get("speaker") != "화자 미분리"}) or "미분리"
        document.add_table([["통화 길이", "화자 수", "검토 표현"], [str(payload.get("duration", "-")), str(speakers), f"{len(payload.get('findings', []))}건"]], header_bg="#123D73", cell_colors={(1, 0): "#EAF4FF", (1, 1): "#EAF4FF", (1, 2): "#FFF0ED"}, col_widths=[14000, 14000, 14000])
        document.add_paragraph("CALL INTELLIGENCE BRIEFING", bold=True, font_size=10, text_color="#2876BF", alignment="CENTER")
        document.add_heading("1. AI 녹취 요약", level=2)
        document.add_paragraph(payload.get("summary", "요약 정보가 없습니다."))
        document.add_heading("2. 요청·결정 및 후속조치", level=2)
        document.add_bullet_list(payload.get("requests") or ["별도로 추출된 요청사항이 없습니다."])
        document.add_heading("3. 특이표현 검토", level=2)
        document.add_paragraph("검토 기준: 욕설·모욕, 성적 발언, 위협성 표현, 법적 조치 언급, 반복 민원, 격앙·폭언", italic=True, text_color="#637B94")
        findings_list = payload.get("findings") or []
        if findings_list:
            document.add_table(
                [["시간", "화자", "유형", "검토 발언"]] + [[item.get("time", "-"), item.get("speaker", "화자 미분리"), item.get("label", "검토 표현"), item.get("text", "")] for item in findings_list],
                header_bg="#123D73", col_widths=[6500, 9000, 11500, 15500],
                cell_margin=(420, 420, 260, 260), page_break="CELL", repeat_header=True,
            )
        else:
            document.add_paragraph("검토 표현이 발견되지 않았습니다.")
        document.add_page_break()
        transcript_chunks = [transcript[index:index + 12] for index in range(0, len(transcript), 12)] or [[]]
        for page_index, chunk in enumerate(transcript_chunks, start=1):
            heading = "4. 녹취 전문" if page_index == 1 else f"4. 녹취 전문 (계속 {page_index})"
            document.add_heading(heading, level=2)
            document.add_table(
                [["시간", "화자", "발언"]] + [[row.get("time", "-"), row.get("speaker", "화자 미분리"), row.get("text", "")] for row in chunk],
                header_bg="#123D73", col_widths=[7000, 12000, 23500],
                cell_margin=(420, 420, 260, 260), page_break="CELL", repeat_header=True,
            )
            if page_index < len(transcript_chunks):
                document.add_page_break()
        document.add_paragraph("※ AI 분석 결과는 담당자의 원문 녹취 검토를 거쳐 민원 대응 자료로 활용해야 합니다.", italic=True, text_color="#637B94")
        document.save(filename)
        result = BytesIO(Path(filename).read_bytes())
        result.seek(0)
        return result
    finally:
        if os.path.exists(filename):
            os.unlink(filename)


@app.get("/")
def home():
    return send_from_directory(DIST, "index.html")


@app.get("/setup")
def setup():
    return send_from_directory(DIST, "index.html")


@app.get("/<path:path>")
def static_file(path):
    return send_from_directory(DIST, path)


@app.post("/api/analyze")
def analyze():
    audio = request.files.get("audio")
    if not audio or not audio.filename:
        return jsonify(error="음성 파일을 선택해 주세요."), 400
    suffix = Path(audio.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return jsonify(error="MP3, WAV, M4A 파일만 분석할 수 있습니다."), 400

    handle, temp_path = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    normalized_path = f"{temp_path}.speech.wav"
    try:
        audio.save(temp_path)
        # Normalize speech volume and remove low/high-frequency noise before STT.
        ffmpeg = ffmpeg_path()
        subprocess.run(
            [ffmpeg, "-y", "-i", temp_path, "-ar", "16000", "-ac", "1", "-af", "highpass=f=80,lowpass=f=7600,loudnorm", normalized_path],
            check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        # For spoken calls/meetings VAD removes music and room noise. A sparse-result
        # fallback below keeps song lyrics or unusually quiet recordings from being lost.
        segments, info = load_model().transcribe(
            normalized_path,
            language="ko",
            beam_size=8,
            best_of=8,
            vad_filter=True,
            condition_on_previous_text=True,
            hotwords=PROFANITY_HOTWORDS,
        )
        segments = list(segments)
        recognized_characters = sum(len(segment.text.strip()) for segment in segments)
        if recognized_characters < max(12, int(info.duration * 1.2)):
            segments, info = load_model().transcribe(
                normalized_path, language="ko", beam_size=8, best_of=8,
                vad_filter=False, condition_on_previous_text=True, hotwords=PROFANITY_HOTWORDS,
            )
            segments = list(segments)
        rows = [
            {
                "time": timestamp(s.start),
                "text": s.text.strip(),
                "speaker": "화자 미분리",
                "start": s.start,
                "end": s.end,
            }
            for s in segments
            if s.text.strip()
        ]
        if not rows:
            return jsonify(error="음성을 인식하지 못했습니다. 음량이 충분한지와 파일 내용을 확인해 주세요."), 422
        rows = merge_turns(assign_speakers(rows, temp_path))
        full_text = " ".join(row["text"] for row in rows)
        key_terms = keywords(full_text)
        return jsonify(
            filename=audio.filename, duration=timestamp(info.duration),
            title=title_from_transcript(rows, key_terms), summary=summary(rows, key_terms),
            keywords=key_terms, requests=requests(rows), findings=findings(rows), transcript=rows,
        )
    except Exception as error:
        app.logger.exception("Audio analysis failed")
        return jsonify(error=f"분석 엔진 오류: {type(error).__name__} — {str(error)[:240]}"), 422
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        if os.path.exists(normalized_path):
            os.unlink(normalized_path)


def run_queued_analysis(job_id, upload_path, filename):
    """Keep long Whisper jobs out of the public tunnel's request lifetime."""
    try:
        with open(upload_path, "rb") as source:
            response = app.test_client().post(
                "/api/analyze",
                data={"audio": (source, filename)},
                content_type="multipart/form-data",
            )
        payload = response.get_json(silent=True)
        with analysis_jobs_lock:
            analysis_jobs[job_id] = (
                {"status": "complete", "result": payload}
                if response.status_code == 200 and payload
                else {"status": "failed", "error": (payload or {}).get("error", "분석 결과를 읽지 못했습니다.")}
            )
    except Exception as error:
        app.logger.exception("Queued audio analysis failed")
        with analysis_jobs_lock:
            analysis_jobs[job_id] = {"status": "failed", "error": f"분석 엔진 오류: {type(error).__name__} — {str(error)[:240]}"}
    finally:
        if os.path.exists(upload_path):
            os.unlink(upload_path)


@app.post("/api/queue")
def queue_analysis():
    audio = request.files.get("audio")
    if not audio or not audio.filename:
        return jsonify(error="음성 파일을 선택해 주세요."), 400
    suffix = Path(audio.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return jsonify(error="MP3, WAV, M4A, MP4 파일만 분석할 수 있습니다."), 400
    handle, upload_path = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    audio.save(upload_path)
    job_id = uuid.uuid4().hex
    with analysis_jobs_lock:
        analysis_jobs[job_id] = {"status": "processing"}
    threading.Thread(target=run_queued_analysis, args=(job_id, upload_path, audio.filename), daemon=True).start()
    return jsonify(job_id=job_id, status="processing"), 202


@app.get("/api/queue/<job_id>")
def queued_analysis_status(job_id):
    with analysis_jobs_lock:
        job = analysis_jobs.get(job_id)
    if not job:
        return jsonify(error="분석 작업을 찾을 수 없습니다."), 404
    return jsonify(job)


@app.post("/api/settings/hf-token")
def save_hf_token():
    token = (request.get_json(silent=True) or {}).get("token", "").strip()
    if not token.startswith("hf_") or len(token) < 12:
        return jsonify(error="Hugging Face 토큰(hf_로 시작)을 확인해 주세요."), 400
    (DATA_ROOT / ".env").write_text(f"HF_TOKEN={token}\n", encoding="utf-8")
    os.environ["HF_TOKEN"] = token
    return jsonify(ok=True)


@app.post("/api/export/docx")
def export_docx():
    payload = request.get_json(silent=True) or {}
    if not payload.get("transcript"):
        return jsonify(error="내보낼 분석 결과가 없습니다."), 400
    report = build_report(payload)
    return send_file(
        report,
        as_attachment=True,
        download_name="화성시_AI_통화분석보고서.docx",
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.post("/api/export/hwp")
def export_hwp():
    payload = request.get_json(silent=True) or {}
    if not payload.get("transcript"):
        return jsonify(error="내보낼 분석 결과가 없습니다."), 400
    try:
        report = build_hwp_report(payload)
        return send_file(
            report,
            as_attachment=True,
            download_name="화성시_AI_통화분석보고서.hwp",
            mimetype="application/x-hwp",
        )
    except Exception as error:
        app.logger.exception("HWP export failed")
        return jsonify(error=f"한글 보고서를 만들지 못했습니다: {str(error)[:160]}"), 500


@app.post("/api/export/hwpx")
def export_hwpx():
    payload = request.get_json(silent=True) or {}
    if not payload.get("transcript"):
        return jsonify(error="내보낼 분석 결과가 없습니다."), 400
    try:
        report = build_hwpx_report(payload)
        return send_file(report, as_attachment=True, download_name="화성시_AI_통화분석보고서.hwpx", mimetype="application/vnd.hancom.hwpx")
    except Exception as error:
        app.logger.exception("HWPX export failed")
        return jsonify(error=f"한글 보고서를 만들지 못했습니다: {str(error)[:160]}"), 500


@app.errorhandler(413)
def file_too_large(_error):
    return jsonify(error="파일 크기는 500MB 이하만 지원합니다."), 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
