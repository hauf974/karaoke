import json
import logging
import shutil
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from app.models import TrackStatus

from . import align
from .align import AlignConfig, AlignmentError, WhisperSession
from .download import DownloadError, DownloadResult, download_audio
from .library import slugify
# `fetch_lyrics` (LRCLIB exact seul) reste exposé ici : le workflow local d'Arnaud
# l'appelle sous le nom `orchestrator.fetch_lyrics` (version d'interface 7).
from .lyrics import (  # noqa: F401
    NO_LYRICS,
    NOTHING_FOUND,
    FoundLyrics,
    LyricsResult,
    fetch_lyrics,
    find_lyrics,
    has_exact_synced_lyrics,
)
from .normalize import normalize
from .reliability import ReliabilityCheckFailed
from .separate import release_model, select_device, separate
from .types import PipelineInput, PipelineResult
from .version_choice import STATUS_OK, Candidate, choose_version

log = logging.getLogger("worker.pipeline")

WORDS_FILE = "words.json"


@contextmanager
def timed(job_id: int, step: str, on_step: Callable[[str], None] | None = None):
    if on_step is not None:
        on_step(step)
    started = time.monotonic()
    try:
        yield
    finally:
        seconds = time.monotonic() - started
        log.info("event=step_finished job_id=%s step=%s seconds=%.1f", job_id, step, seconds)


def work_directory(work_root: Path, job_id: int) -> Path:
    return work_root / f"import-{job_id}"


def resolve_metadata(pipeline_input: PipelineInput, downloaded: DownloadResult) -> tuple[str, str]:
    if pipeline_input.artist and pipeline_input.title:
        return pipeline_input.artist, pipeline_input.title
    if downloaded.artist and downloaded.track:
        return downloaded.artist, downloaded.track
    video_title = downloaded.title or "Titre inconnu"
    if " - " in video_title:
        artist, title = video_title.split(" - ", 1)
        return artist.strip(), title.strip()
    return downloaded.uploader or "Artiste inconnu", video_title


def free_directory(library_dir: Path, artist: str, title: str, job_id: int) -> Path:
    directory = library_dir / slugify(artist) / slugify(title)
    if directory.exists():
        directory = directory.with_name(f"{directory.name}-{job_id}")
    return directory


def pick_version(pipeline_input: PipelineInput) -> Candidate:
    """Version à télécharger pour une demande par artiste et titre (section 5).

    Si aucun candidat n'est conforme, la demande part « à vérifier », sauf si
    l'administrateur a forcé le passage après avoir vérifié lui-même : le
    meilleur candidat est alors téléchargé.
    """
    if not (pipeline_input.artist and pipeline_input.title):
        raise DownloadError("Ni URL ni couple artiste et titre dans la demande d'import")
    candidate = choose_version(
        pipeline_input.artist, pipeline_input.title, has_synced_lyrics=has_exact_synced_lyrics
    )
    log.info(
        "event=version_chosen job_id=%s status=%s source=%s score=%s duration=%s url=%s "
        "found=%r album=%r remark=%r",
        pipeline_input.job_id, candidate.status, candidate.source, candidate.score,
        candidate.duration, candidate.url, f"{candidate.artist} : {candidate.title}",
        candidate.album, candidate.remark,
    )
    if candidate.status != STATUS_OK and not pipeline_input.bypass_reliability_check:
        raise ReliabilityCheckFailed(
            f"Aucune version conforme trouvée. Meilleur candidat : « {candidate.artist} : "
            f"{candidate.title} » ({candidate.remark}), {candidate.url}"
        )
    return candidate


def write_words(destination: Path, document: dict, job_id: int) -> None:
    (destination / WORDS_FILE).write_text(
        json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    summary = document["resume"]
    log.info(
        "event=calage job_id=%s niveau=%s libelle=%r raison=%r langue=%s modele=%s",
        job_id, summary["niveau"], align.LEVEL_LABELS.get(summary["niveau"], summary["niveau"]),
        summary["raison"], document["langue"], document["modele"],
    )


def attach_lyrics(
    found: FoundLyrics,
    destination: Path,
    vocal_path: Path,
    duration: float | None,
    config: AlignConfig,
    job_id: int,
    on_step: Callable[[str], None] | None = None,
    session_factory: Callable[[AlignConfig, str], WhisperSession] | None = None,
) -> LyricsResult:
    """Écrit lyrics.lrc (et words.json si le calage réussit) ou lyrics.txt.

    Le calage au mot n'est jamais bloquant : en cas d'échec, la piste garde ses
    paroles ligne à ligne. Seul un texte brut a besoin de Whisper pour devenir
    un .lrc ; sans alignement possible, il reste en lyrics.txt (paroles manquantes).
    """
    if found.kind == "none":
        return NO_LYRICS
    lrc_path = destination / "lyrics.lrc"
    if found.kind == "elrc":
        lrc_path.write_text(found.lrc, encoding="utf-8")
        language, _ = align.guess_language(found.lrc)
        write_words(destination, align.elrc_document(list(found.elrc), found.lrc, language), job_id)
        return LyricsResult(lrc_path, synced=True)

    if found.kind == "synced":
        lrc_path.write_text(found.lrc, encoding="utf-8")
    use_whisper = config.enabled and align.whisper_available()
    if not use_whisper:
        log.info("event=calage_skipped job_id=%s reason=%s", job_id,
                 "disabled" if not config.enabled else "stable_ts_missing")
    else:
        open_session = session_factory or WhisperSession
        try:  # un calage raté (même le choix du périphérique) ne doit jamais faire échouer l'import
            with timed(job_id, "align", on_step), open_session(config, select_device()) as session:
                text = found.lrc or found.plain
                try:
                    language, origin = align.choose_language(text, session, vocal_path)
                    log.info("event=language job_id=%s langue=%s origine=%r", job_id, language, origin)
                    if found.kind == "synced":
                        write_words(destination, align.check_timing(vocal_path, found.lrc, language, session), job_id)
                    else:
                        lrc, document = align.align_plain_text(vocal_path, found.plain, language, session, duration)
                        lrc_path.write_text(lrc, encoding="utf-8")
                        write_words(destination, document, job_id)
                except AlignmentError as error:
                    log.warning("event=calage_failed job_id=%s error=%s", job_id, error)
        except Exception:
            log.exception("event=calage_failed job_id=%s", job_id)
    if lrc_path.exists():
        return LyricsResult(lrc_path, synced=True)
    path = destination / "lyrics.txt"
    path.write_text(found.plain, encoding="utf-8")
    return LyricsResult(path, synced=False)


def run(
    pipeline_input: PipelineInput,
    work_root: Path = Path("/tmp"),
    library_dir: Path = Path("/library"),
    torch_threads: int = 1,
    on_step: Callable[[str], None] | None = None,
    align_config: AlignConfig | None = None,
) -> PipelineResult:
    job_id = pipeline_input.job_id
    workdir = work_directory(work_root, job_id)
    config = align_config or AlignConfig.from_env()
    try:
        source_input = pipeline_input
        if pipeline_input.youtube_url is None:
            # Section 5 : ne s'applique qu'aux demandes résolues par recherche, pas à
            # un import par URL explicite (vidéo déjà choisie).
            with timed(job_id, "search", on_step):
                candidate = pick_version(pipeline_input)
            source_input = replace(pipeline_input, youtube_url=candidate.url)

        with timed(job_id, "download", on_step):
            downloaded = download_audio(source_input, workdir)
        log.info(
            "event=download_info job_id=%s uploader=%r title=%r duration=%s",
            job_id, downloaded.uploader, downloaded.title, downloaded.duration_seconds,
        )

        artist, title = resolve_metadata(pipeline_input, downloaded)

        with timed(job_id, "normalize", on_step):
            normalized = normalize(downloaded.wav_path, workdir / "normalized.wav")

        with timed(job_id, "separate", on_step):
            stems = separate(normalized, workdir / "stems", torch_threads=torch_threads)
        # Demucs libéré avant Whisper : les deux modèles ne tiennent pas ensemble
        # sous la limite mémoire du conteneur (section 4 du sprint 5).
        release_model()

        destination = free_directory(library_dir, artist, title, job_id)
        destination.mkdir(parents=True)
        shutil.move(stems.vocal_path, destination / "vocal.opus")
        shutil.move(stems.instrumental_path, destination / "instrumental.opus")
        relative = destination.relative_to(library_dir)

        with timed(job_id, "lyrics", on_step):
            try:
                found = find_lyrics(artist, title, downloaded.duration_seconds)
            except Exception:  # une réponse inattendue d'une source ne doit pas faire échouer l'import
                log.exception("event=lyrics_failed job_id=%s", job_id)
                found = NOTHING_FOUND
        log.info("event=lyrics_source job_id=%s kind=%s source=%s", job_id, found.kind, found.source)
        lyrics = attach_lyrics(
            found, destination, destination / "vocal.opus", downloaded.duration_seconds,
            config, job_id, on_step,
        )

        return PipelineResult(
            artist=artist,
            title=title,
            duration_seconds=float(downloaded.duration_seconds or 0),
            vocal_path=str(relative / "vocal.opus"),
            instrumental_path=str(relative / "instrumental.opus"),
            lyrics_path=str(relative / lyrics.path.name) if lyrics.path else None,
            status=TrackStatus.READY if lyrics.synced else TrackStatus.LYRICS_MISSING,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
