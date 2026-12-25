import uuid

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from . import youtube
from .db import Course, Resource


class Reference(BaseModel):
    url: str = Field(min_length=1, max_length=500)


class VideoImport(BaseModel):
    course_id: str = Field(default='', max_length=100)
    course_title: str = Field(default='', max_length=200)
    course_description: str = Field(default='', max_length=5000)
    video_ids: list[str] = Field(min_length=1, max_length=youtube.MAX_PLAYLIST)
    topic: str = Field(min_length=1, max_length=100)
    level: str = Field(min_length=1, max_length=100)

    @field_validator('video_ids')
    @classmethod
    def valid_ids(cls, values):
        if any(not youtube.VIDEO_ID.fullmatch(v) for v in values):
            raise ValueError('Identifiant YouTube invalide')
        return list(dict.fromkeys(values))


def clean_tags(tags):
    return list(dict.fromkeys(t.strip() for t in tags if 0 < len(t.strip()) <= 80))[:20]


def install_youtube(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def ask(function, *args):
        try:
            return function(*args)
        except youtube.YouTubeError as error:
            raise HTTPException(error.status, str(error))

    @app.get('/admin/youtube/status')
    def status(user=Depends(admin)):
        return {'configured': youtube.configured()}

    @app.get('/admin/youtube/search')
    def search(q: str = Query(min_length=2, max_length=200), user=Depends(admin)):
        return {'kind': 'search', 'title': '', 'description': '', 'videos': ask(youtube.search, q)}

    @app.post('/admin/youtube/preview')
    def preview(data: Reference, user=Depends(admin)):
        reference = youtube.parse_reference(data.url)
        if not reference:
            raise HTTPException(422, 'Collez un lien YouTube de vidéo ou de playlist')
        kind, id_ = reference
        if kind == 'playlist':
            return {'kind': kind, **ask(youtube.playlist, id_)}
        found = ask(youtube.videos, [id_])
        if not found:
            raise HTTPException(404, 'Vidéo YouTube introuvable ou privée')
        return {'kind': kind, 'title': found[0]['title'], 'description': found[0]['description'], 'videos': found}

    @app.post('/admin/youtube/import', status_code=201)
    def import_videos(data: VideoImport, user=Depends(admin), db=Depends(db_session)):
        if data.course_id:
            course = db.get(Course, data.course_id)
            if not course:
                raise HTTPException(404, 'Cours introuvable')
            if course.archived:
                raise HTTPException(422, 'Choisissez un cours actif')
        elif data.course_title.strip():
            course = None
        else:
            raise HTTPException(422, 'Choisissez un cours ou indiquez le titre du nouveau cours')
        # Les métadonnées viennent toujours de YouTube, jamais du navigateur.
        found = {v['youtube_id']: v for v in ask(youtube.videos, data.video_ids)}
        existing = set(db.scalars(select(Resource.youtube_id).where(Resource.course_id == course.id, Resource.youtube_id.is_not(None)))) if course else set()
        position = (db.scalar(select(func.max(Resource.position)).where(Resource.course_id == course.id)) or 0) if course else 0
        rows, skipped = [], []
        for id_ in data.video_ids:
            video = found.get(id_)
            reason = 'Vidéo introuvable ou privée' if not video else 'Déjà dans ce cours' if id_ in existing else video['problem']
            if reason:
                skipped.append({'youtube_id': id_, 'title': video['title'] if video else id_, 'reason': reason})
                continue
            position += 1
            rows.append(Resource(id=str(uuid.uuid4()), title=video['title'][:200], description=video['description'][:5000], topic=data.topic.strip(), level=data.level, kind='video', duration=video['duration'], url='https://www.youtube.com/watch?v=' + id_, tags=clean_tags(video['tags']), youtube_id=id_, position=position))
        # Aucun cours vide créé si toutes les vidéos sont refusées.
        if not rows and course is None:
            raise HTTPException(422, 'Aucune vidéo importable : ' + skipped[0]['reason'])
        if course is None:
            course = Course(id=str(uuid.uuid4()), title=data.course_title.strip(), description=data.course_description)
            db.add(course)
            db.flush()
        for row in rows:
            row.course_id = course.id
        db.add_all(rows)
        db.commit()
        return {'course_id': course.id, 'course_title': course.title, 'created': len(rows), 'skipped': skipped}
