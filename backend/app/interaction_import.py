"""Import administrateur d’interactions JSON. Format : docs/IMPORT.md."""
import hashlib
import json
import secrets
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from . import youtube
from .data_policy import policy, pseudonym
from .db import Event, Feedback, IngestionRecord, LearningSession, Resource, User, now
from .events import EVENT_TYPES, MAX_INTERVAL, event_error, safe_payload

MAX_EVENTS = 50000
MAX_BYTES = 40 * 1024 * 1024
NAMESPACE = uuid.UUID('5b0d7a0e-6c7f-4f0c-9a43-0d6f2f6f5a10')
FEEDBACK_TYPES = ('favorite', 'useful')


class Interaction(BaseModel):
    """Un élément du fichier. Les champs inconnus sont ignorés."""
    model_config = ConfigDict(allow_inf_nan=False, coerce_numbers_to_str=True)
    user: str = Field(min_length=1, max_length=254)
    resource: str = Field(min_length=1, max_length=500)
    event_type: str = Field(max_length=50)
    occurred_at: datetime
    position_seconds: float | None = Field(default=None, ge=0)
    payload: dict = Field(default_factory=dict)
    value: bool = True
    event_id: str = Field(default='', max_length=200)
    session_id: str = Field(default='', max_length=200)
    sequence: int = Field(default=1, ge=1, le=2_000_000_000)


ALIASES = {
    'user': ('user', 'email', 'participant', 'user_id'),
    'resource': ('resource', 'resource_id', 'youtube_id', 'url'),
    'event_type': ('event_type', 'type'),
    'occurred_at': ('occurred_at', 'timestamp', 'date'),
    'position_seconds': ('position_seconds', 'position'),
    'event_id': ('event_id', 'event'),
    'session_id': ('session_id', 'session'),
}


def normalize(raw):
    if not isinstance(raw, dict):
        raise ValueError('Objet JSON attendu')
    data = {k: raw[k] for k in ('payload', 'value', 'sequence') if raw.get(k) is not None}
    for field, names in ALIASES.items():
        value = next((raw[n] for n in names if raw.get(n) not in (None, '')), None)
        if value is not None:
            data[field] = value
    if isinstance(data.get('payload', {}), dict):
        # from/to acceptés à la racine pour les fichiers écrits à la main.
        extra = {k: raw[k] for k in ('from_seconds', 'to_seconds', 'from_rate', 'to_rate') if k in raw}
        data['payload'] = {**extra, **data.get('payload', {})}
    try:
        item = Interaction.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        field = str(first['loc'][0]) if first['loc'] else 'élément'
        raise ValueError(('Champ manquant : ' if first['type'] == 'missing' else 'Champ invalide : ') + field)
    when = item.occurred_at if item.occurred_at.tzinfo else item.occurred_at.replace(tzinfo=timezone.utc)
    try:
        item.occurred_at = when.astimezone(timezone.utc)
    except OverflowError:
        raise ValueError('Champ invalide : occurred_at')
    if item.occurred_at > now() + timedelta(days=1):
        raise ValueError('Date dans le futur')
    return item


def chunks(values, size=500):
    values = list(values)
    for start in range(0, len(values), size):
        yield values[start:start + size]


def expand(item, duration):
    """« view » (plage regardée) devient des heartbeats de 60 s maximum."""
    if item.event_type != 'view':
        payload = safe_payload(item.payload)
        position = item.position_seconds
        if position is None:
            position = payload.get('to_seconds', 0) if item.event_type in ('heartbeat', 'seek') else 0
        return [(item.event_type, position, payload)]
    start = item.payload.get('from_seconds', 0)
    end = item.payload.get('to_seconds', duration)
    error = event_error('seek', 0, {'from_seconds': start, 'to_seconds': end}, duration)
    if error or end <= start:
        raise ValueError('Intervalle invalide')
    result = []
    while start < end:
        stop = min(end, start + MAX_INTERVAL)
        result.append(('heartbeat', stop, {'from_seconds': start, 'to_seconds': stop}))
        start = stop
    return result


class Importer:
    def __init__(self, db, create_users):
        self.db, self.create_users = db, create_users
        self.key = policy(db).pseudonym_key
        users = list(db.scalars(select(User)))
        self.users = {}
        for user in users:
            for name in (pseudonym(self.key, 'participant', user.id), user.id, user.email):
                self.users[name] = user
        self.resources, by_youtube = {}, defaultdict(list)
        for r in db.scalars(select(Resource).order_by(Resource.archived, Resource.id)):
            self.resources[r.id] = r
            if r.youtube_id:
                by_youtube[r.youtube_id].append(r)
        self.by_youtube = by_youtube
        self.new_users, self.password_hash = [], None

    def resource(self, reference):
        if reference in self.resources:
            return self.resources[reference]
        parsed = youtube.parse_reference(reference)
        if parsed and parsed[0] == 'playlist' and '/' in reference:
            # watch?v=…&list=… : ici, c’est la vidéo regardée qui compte.
            from urllib.parse import parse_qs, urlparse
            parsed = ('video', parse_qs(urlparse(reference).query).get('v', [''])[0])
        rows = self.by_youtube.get(parsed[1], []) if parsed else []
        if not rows:
            raise ValueError('Ressource inconnue : ' + reference[:100])
        if len(rows) > 1:
            raise ValueError('Vidéo présente dans plusieurs cours : utilisez resource_id')
        return rows[0]

    def user(self, reference):
        reference = reference.strip()
        found = self.users.get(reference) or self.users.get(reference.lower())
        if found:
            return found
        if not self.create_users:
            raise ValueError('Apprenant inconnu : ' + reference[:100])
        if self.password_hash is None:
            from .main import passwords
            # Secret aléatoire jamais communiqué : aucun de ces comptes ne permet de se connecter.
            self.password_hash = passwords.hash(secrets.token_urlsafe(32))
        import re
        email = reference.lower() if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', reference) else f'import-{hashlib.sha256(reference.encode()).hexdigest()[:16]}@import.invalid'
        user = self.users.get(email)
        if not user:
            user = User(id=str(uuid.uuid5(NAMESPACE, 'user:' + email)), email=email, password_hash=self.password_hash, interests=[], role='learner', level='')
            self.new_users.append(user)
            self.users[email] = user
        self.users[reference] = user
        return user

    def run(self, rows):
        errors, events, sessions, feedback = [], {}, {}, {}
        counts = Counter()

        def reject(index, reason):
            counts['rejected'] += 1
            if len(errors) < 50:
                errors.append({'index': index, 'reason': reason})

        for index, raw in enumerate(rows):
            try:
                item = normalize(raw)
                if item.event_type not in EVENT_TYPES and item.event_type not in ('view', *FEEDBACK_TYPES):
                    raise ValueError('Type d’interaction inconnu : ' + item.event_type)
                resource = self.resource(item.resource)
                if item.event_type == 'view' and resource.kind != 'video':
                    raise ValueError('« view » concerne uniquement les vidéos')
                expanded = [] if item.event_type in FEEDBACK_TYPES else expand(item, resource.duration)
                for type_, position, payload in expanded:
                    error = event_error(type_, position, payload, resource.duration)
                    if error:
                        raise ValueError(error)
                user = self.user(item.user)
            except ValueError as error:
                reject(index, str(error))
                continue
            if item.event_type in FEEDBACK_TYPES:
                key = (user.id, resource.id, item.event_type)
                if key not in feedback or feedback[key][0] <= item.occurred_at:
                    feedback[key] = (item.occurred_at, item.value)
                counts['feedback'] += 1
                continue
            session = str(uuid.uuid5(NAMESPACE, f'session:{user.id}:{resource.id}:{item.session_id or item.occurred_at.date()}'))
            for part, (type_, position, payload) in enumerate(expanded):
                if item.event_id:
                    try:
                        id_ = str(uuid.UUID(item.event_id)) if len(expanded) == 1 else ''
                    except ValueError:
                        id_ = ''
                    id_ = id_ or str(uuid.uuid5(NAMESPACE, f'event:{item.event_id}:{part}'))
                else:
                    # Sans identifiant, le contenu sert de clé : réimporter le fichier ne double rien.
                    content = json.dumps([user.id, resource.id, type_, item.occurred_at.isoformat(), position, payload, item.session_id, item.sequence], sort_keys=True)
                    id_ = str(uuid.uuid5(NAMESPACE, 'content:' + content))
                if id_ in events:
                    counts['duplicate'] += 1
                    continue
                events[id_] = (item.event_id, dict(event_id=id_, user_id=user.id, resource_id=resource.id, session_id=session, sequence=item.sequence + part, event_type=type_, occurred_at=item.occurred_at, position_seconds=position, payload=payload, source='import'))
                sessions[session] = min(sessions.get(session, (item.occurred_at,))[0], item.occurred_at), user.id, resource.id

        known = set()
        for part in chunks(events):
            known |= set(self.db.scalars(select(Event.event_id).where(Event.event_id.in_(part))))
        if any(original.startswith('event_') for original, _ in events.values()):
            # Export de cette même plateforme : comparer aux pseudonymes des événements présents.
            present = {pseudonym(self.key, 'event', id_) for id_ in self.db.scalars(select(Event.event_id))}
            known |= {id_ for id_, (original, _) in events.items() if original in present}
        fresh = {id_: data for id_, (_, data) in events.items() if id_ not in known}
        counts['duplicate'] += len(known)
        counts['accepted'] = len(fresh)

        used = {d['user_id'] for d in fresh.values()} | {k[0] for k in feedback}
        self.new_users = [u for u in self.new_users if u.id in used]
        self.db.add_all(self.new_users)
        self.db.flush()
        needed = {d['session_id'] for d in fresh.values()}
        for part in chunks(needed):
            needed = needed - set(self.db.scalars(select(LearningSession.id).where(LearningSession.id.in_(part))))
        self.db.add_all(LearningSession(id=id_, user_id=sessions[id_][1], resource_id=sessions[id_][2], created_at=sessions[id_][0]) for id_ in needed)
        self.db.flush()
        received = now()
        self.db.add_all(Event(received_at=received, **data) for data in fresh.values())
        self.apply_feedback(feedback)
        self.db.flush()
        return {**{k: counts[k] for k in ('accepted', 'duplicate', 'rejected', 'feedback')}, 'created_users': len(self.new_users), 'participants': len(used), 'errors': errors, 'errors_truncated': counts['rejected'] > len(errors)}

    def apply_feedback(self, feedback):
        rows = {}
        for part in chunks({k[0] for k in feedback}):
            rows.update({(f.user_id, f.resource_id): f for f in self.db.scalars(select(Feedback).where(Feedback.user_id.in_(part)))})
        # Un avis déjà donné sur la plateforme, plus récent, n’est pas écrasé.
        limits = {key: row.updated_at.replace(tzinfo=timezone.utc) for key, row in rows.items()}
        for (user_id, resource_id, type_), (when, value) in feedback.items():
            key = (user_id, resource_id)
            if key in limits and limits[key] > when:
                continue
            if key not in rows:
                rows[key] = Feedback(user_id=user_id, resource_id=resource_id, useful=None, favorite=False, updated_at=when)
                self.db.add(rows[key])
            setattr(rows[key], type_, value)
            rows[key].updated_at = max(rows[key].updated_at.replace(tzinfo=timezone.utc), when)


def install_import(app, db_session, current_user):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    @app.post('/admin/imports/interactions')
    def import_interactions(data: dict | list = Body(), dry_run: bool = Query(False), create_users: bool = Query(True), user=Depends(admin), db=Depends(db_session)):
        rows = data if isinstance(data, list) else data.get('events', data.get('interactions'))
        if not isinstance(rows, list) or not rows:
            raise HTTPException(422, 'Le fichier doit contenir une liste d’interactions, ou un objet avec « events » ou « interactions »')
        if len(rows) > MAX_EVENTS:
            raise HTTPException(413, f'Maximum {MAX_EVENTS} interactions par fichier')
        report = Importer(db, create_users).run(rows)
        if dry_run:
            db.rollback()
        else:
            db.add(IngestionRecord(user_id=user.id, accepted=report['accepted'], duplicate=report['duplicate'], rejected=report['rejected']))
            db.commit()
        return {'dry_run': dry_run, **report}
