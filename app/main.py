from datetime import date, datetime, timedelta
from io import BytesIO
import os
import re
import secrets
import sys
from functools import wraps
from getpass import getpass

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash

if __package__:
    from .database.auth import (
        DATABASE_ERRORS,
        INTEGRITY_ERRORS,
        cast_poll_vote,
        create_notice,
        create_event,
        create_user,
        delete_notice,
        delete_event,
        delete_user,
        get_event,
        get_notice,
        get_poll_configuration,
        get_poll_results,
        get_user_by_id,
        get_user_password_hash,
        get_user_by_username,
        has_master_user,
        init_auth_db,
        list_events,
        list_notices,
        list_poll_configurations,
        list_public_members,
        list_users,
        update_event,
        update_notice,
        update_user,
        update_user_profile,
        update_user_role,
    )
    from .database.system import (
        confirm_system_proof,
        create_system_challenge,
        get_pending_system_notification,
        get_system_ranking,
        init_system_db,
        list_system_challenges,
        list_system_week_assignments,
        mark_system_notification_seen,
        run_system_scheduler,
        set_system_enabled,
        submit_system_completion,
        system_schedule_needed,
        system_challenge_count,
        system_is_enabled,
        system_user_count,
    )
    from .storage import delete_image, image_url, save_image
else:
    from database.auth import (
        DATABASE_ERRORS,
        INTEGRITY_ERRORS,
        cast_poll_vote,
        create_notice,
        create_event,
        create_user,
        delete_notice,
        delete_event,
        delete_user,
        get_event,
        get_notice,
        get_poll_configuration,
        get_poll_results,
        get_user_by_id,
        get_user_password_hash,
        get_user_by_username,
        has_master_user,
        init_auth_db,
        list_events,
        list_notices,
        list_poll_configurations,
        list_public_members,
        list_users,
        update_event,
        update_notice,
        update_user,
        update_user_profile,
        update_user_role,
    )
    from database.system import (
        confirm_system_proof,
        create_system_challenge,
        get_pending_system_notification,
        get_system_ranking,
        init_system_db,
        list_system_challenges,
        list_system_week_assignments,
        mark_system_notification_seen,
        run_system_scheduler,
        set_system_enabled,
        submit_system_completion,
        system_schedule_needed,
        system_challenge_count,
        system_is_enabled,
        system_user_count,
    )
    from storage import delete_image, image_url, save_image

app = Flask(__name__)
secret_key = os.environ.get("SECRET_KEY")
if os.environ.get("VERCEL") and len(secret_key or "") < 32:
    raise RuntimeError("Configure SECRET_KEY com pelo menos 32 caracteres no Vercel.")
if os.environ.get("VERCEL") and not os.environ.get("DATABASE_URL"):
    raise RuntimeError("Configure DATABASE_URL para usar o banco persistente.")
if os.environ.get("VERCEL") and not (
    os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
):
    raise RuntimeError("Configure as credenciais do Supabase Storage no Vercel.")
if os.environ.get("VERCEL") and len(os.environ.get("CRON_SECRET", "")) < 16:
    raise RuntimeError("Configure CRON_SECRET com pelo menos 16 caracteres no Vercel.")
app.config["SECRET_KEY"] = secret_key or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("VERCEL"))
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
app.permanent_session_lifetime = timedelta(days=30)

init_auth_db()
init_system_db()


@app.context_processor
def inject_image_url():
    return {"uploaded_image_url": image_url}


PROFILE_FUNCTIONS = (
    "Altista",
    "Defeituoso",
    "Pantchaino",
    "Pantchaina",
    "Ciço anão",
    "Lazaró",
    "Matador de Exu",
    "Lenhador de Fantasma",
    "Winchester",
    "Snorlax",
    "Invertido",
)
PROFILE_STATUSES = {
    "Estressado": "status-stressed",
    "Feliz": "status-happy",
    "Calmo": "status-calm",
    "Doido": "status-wild",
}
PROFILE_SEXES = ("Masculino", "Feminino", "Outros", "Macaco", "Alienígena", "Bilu-teteia")


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            flash("Entre na sua conta para acessar seu perfil.", "error")
            return redirect(url_for("login"))

        user = get_user_by_id(user_id)
        if user is None:
            session.clear()
            flash("Sua sessão expirou. Entre novamente.", "error")
            return redirect(url_for("login"))

        g.current_user = user
        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if g.current_user["papel"] not in {"admin", "mestre"}:
            abort(403)
        return view(*args, **kwargs)

    return wrapped_view


def master_required(view):
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if g.current_user["papel"] != "mestre":
            abort(403)
        return view(*args, **kwargs)

    return wrapped_view


@app.context_processor
def inject_csrf_token():
    def csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]

    return {"csrf_token": csrf_token}


@app.before_request
def validate_csrf_token():
    if request.method == "POST":
        token = session.get("_csrf_token")
        submitted_token = request.form.get("_csrf_token", "")
        if not token or not secrets.compare_digest(token, submitted_token):
            abort(400, description="Token de segurança inválido. Atualize a página e tente novamente.")


def validate_user_fields(nome, usuario, email, senha=None, confirmar_senha=None):
    if not nome or len(nome) > 80:
        return "Informe o nome (até 80 caracteres)."
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", usuario):
        return "O usuário deve ter de 3 a 30 caracteres: letras, números, ponto, hífen ou sublinhado."
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return "Informe um e-mail válido."
    if senha is not None:
        if len(senha) < 8 or len(senha) > 128:
            return "A senha deve ter entre 8 e 128 caracteres."
        if senha != confirmar_senha:
            return "As senhas não coincidem."
    return None


def save_profile_picture(upload, user_id):
    upload.stream.seek(0, os.SEEK_END)
    upload_size = upload.stream.tell()
    upload.stream.seek(0)
    if upload_size > 5 * 1024 * 1024:
        raise ValueError("A foto deve ter até 5 MB.")

    try:
        image = Image.open(upload.stream)
        if image.format not in {"JPEG", "PNG", "GIF", "WEBP"}:
            raise ValueError("Envie uma imagem JPG, PNG, GIF ou WebP.")
        if image.width * image.height > 20_000_000:
            raise ValueError("A imagem é grande demais. Reduza a resolução e tente novamente.")
        image.load()
        image = ImageOps.exif_transpose(image)
        image.thumbnail((600, 600))
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        image_data = BytesIO()
        image.save(image_data, format="WEBP", quality=85, method=6)
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Não foi possível ler essa imagem. Escolha um arquivo de imagem válido.") from error

    filename = f"user_{user_id}_{secrets.token_hex(12)}.webp"
    save_image("profiles", filename, image_data.getvalue())
    return filename


def remove_profile_picture(filename):
    delete_image("profiles", filename)


def save_event_image(upload):
    upload.stream.seek(0, os.SEEK_END)
    upload_size = upload.stream.tell()
    upload.stream.seek(0)
    if upload_size > 5 * 1024 * 1024:
        raise ValueError("A imagem do evento deve ter até 5 MB.")

    try:
        image = Image.open(upload.stream)
        if image.format not in {"JPEG", "PNG", "GIF", "WEBP"}:
            raise ValueError("Envie uma imagem JPG, PNG, GIF ou WebP.")
        if image.width * image.height > 20_000_000:
            raise ValueError("A imagem é grande demais. Reduza a resolução e tente novamente.")
        image.load()
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1400, 1000))
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        image_data = BytesIO()
        image.save(image_data, format="WEBP", quality=85, method=6)
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Não foi possível ler essa imagem. Escolha um arquivo válido.") from error

    filename = f"event_{secrets.token_hex(12)}.webp"
    save_image("events", filename, image_data.getvalue())
    return filename


def remove_event_image(filename):
    delete_image("events", filename)


def can_manage_user(actor, target):
    if target["papel"] == "mestre" or target["id"] == actor["id"]:
        return False
    return actor["papel"] == "mestre" or target["papel"] == "usuario"


def event_form_values():
    return {
        "nome": request.form.get("nome", "").strip(),
        "local": request.form.get("local", "").strip(),
        "tipo": request.form.get("tipo", "").strip(),
        "data": request.form.get("data", "").strip(),
        "resumo": request.form.get("resumo", "").strip(),
    }


def validate_event(values):
    if not values["nome"] or len(values["nome"]) > 100:
        return "Informe o nome do evento (até 100 caracteres)."
    if not values["local"] or len(values["local"]) > 150:
        return "Informe o local do evento (até 150 caracteres)."
    if not values["tipo"] or len(values["tipo"]) > 50:
        return "Selecione o tipo do evento."
    if not values["data"]:
        return "Informe a data do evento."
    if len(values["resumo"]) > 1000:
        return "O resumo deve ter até 1000 caracteres."
    return None


def poll_form_values():
    if request.form.get("poll_enabled") != "on":
        return None, None

    question = request.form.get("poll_question", "").strip()
    options = [
        option.strip()
        for option in request.form.getlist("poll_option")
        if option.strip()
    ]
    poll = {"question": question, "options": options}

    if not question or len(question) > 200:
        return poll, "Informe a pergunta da enquete (até 200 caracteres)."
    if len(options) < 2:
        return poll, "A enquete precisa ter pelo menos duas opções."
    if len(options) > 6:
        return poll, "A enquete pode ter no máximo seis opções."
    if any(len(option) > 80 for option in options):
        return poll, "Cada opção da enquete pode ter até 80 caracteres."
    if len({option.casefold() for option in options}) != len(options):
        return poll, "As opções da enquete não podem se repetir."
    return poll, None


def attach_poll_configurations(items, poll_configurations):
    results = []
    for item in items:
        result = dict(item)
        result["poll"] = poll_configurations.get(result["poll_id"])
        results.append(result)
    return results


def poll_results_response(poll_id):
    results = get_poll_results(poll_id, g.current_user["id"])
    if results is None:
        abort(404)
    for option in results["options"]:
        for voter in option["voters"]:
            photo = voter.pop("photo")
            voter["photo_url"] = image_url("profiles", photo) if photo else None
    response = jsonify(results)
    response.headers["Cache-Control"] = "no-store"
    return response


def create_master_from_terminal():
    if has_master_user():
        raise SystemExit("Já existe uma conta mestre.")

    print("Criar a conta administradora mestre (a senha não será exibida).")
    nome = input("Nome completo: ").strip()
    usuario = input("Usuário: ").strip().casefold()
    email = input("E-mail: ").strip().casefold()
    senha = getpass("Senha (mínimo 8 caracteres): ")
    confirmar_senha = getpass("Confirme a senha: ")
    error = validate_user_fields(nome, usuario, email, senha, confirmar_senha)
    if error:
        raise SystemExit(error)

    try:
        create_user(nome, usuario, email, senha, papel="mestre")
    except INTEGRITY_ERRORS as error:
        raise SystemExit("Esse usuário ou e-mail já está cadastrado.") from error
    print(f"Conta mestre '{usuario}' criada.")


def days_until_birthday(birth_date, today):
    try:
        next_birthday = date(today.year, birth_date.month, birth_date.day)
    except ValueError:
        next_birthday = date(today.year, 3, 1)

    if next_birthday < today:
        try:
            next_birthday = date(today.year + 1, birth_date.month, birth_date.day)
        except ValueError:
            next_birthday = date(today.year + 1, 3, 1)
    return (next_birthday - today).days


@app.route('/')
@login_required
def homepage():
    return render_template("index.html", events=list_events(), notices=list_notices())


@app.route('/homepage')
def voltar_page():
    return redirect(url_for("homepage"))


@app.route("/membros")
@login_required
def membros():
    today = date.today()
    members = []
    for member in list_public_members():
        age = None
        birthday_in_days = None
        if member["data_nascimento"]:
            try:
                birth_date = date.fromisoformat(member["data_nascimento"])
            except ValueError:
                birth_date = None
            if birth_date and birth_date <= today:
                age = today.year - birth_date.year - (
                    (today.month, today.day) < (birth_date.month, birth_date.day)
                )
                birthday_in_days = days_until_birthday(birth_date, today)
        members.append(
            {
                "nome": member["nome"],
                "foto_perfil": member["foto_perfil"],
                "bio": member["bio"],
                "sexo": member["sexo"],
                "funcao": member["funcao"],
                "status": member["status"],
                "cargo": {
                    "admin": "ADMIN",
                    "usuario": "USUARIO",
                    "mestre": "MASTER",
                }.get(member["papel"], "USUARIO"),
                "idade": age,
                "aniversario_em_dias": birthday_in_days,
            }
        )
    return render_template(
        "membros.html",
        members=members,
        PROFILE_STATUSES=PROFILE_STATUSES,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") is not None and request.method == "GET":
        return redirect(url_for("homepage"))

    if request.method == "POST":
        usuario = request.form.get("usuario", "").strip().casefold()
        senha = request.form.get("senha", "")
        user = get_user_by_username(usuario)

        if user is None or not check_password_hash(user["senha_hash"], senha):
            flash("Usuário ou senha incorretos.", "error")
            return render_template("login.html"), 401

        session.clear()
        session["user_id"] = user["id"]
        if request.form.get("lembrar"):
            session.permanent = True
        return redirect(url_for("homepage"))

    return render_template("login.html")


@app.route("/cadastro-usuario", methods=["GET", "POST"])
def cadastro_usuario():
    flash("As contas são criadas por um administrador.", "error")
    return redirect(url_for("login"))


@app.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        data_nascimento = request.form.get("data_nascimento", "").strip()
        sexo = request.form.get("sexo", "").strip()
        bio = request.form.get("bio", "").strip()
        funcao = request.form.get("funcao", "").strip()
        status = request.form.get("status", "").strip()
        senha_atual = request.form.get("senha_atual", "")
        nova_senha = request.form.get("nova_senha", "")
        confirmar_senha = request.form.get("confirmar_senha", "")

        error = None
        if not nome or len(nome) > 80:
            error = "Informe seu nome ou apelido (até 80 caracteres)."
        elif len(bio) > 500:
            error = "A bio deve ter até 500 caracteres."
        elif sexo and sexo not in PROFILE_SEXES:
            error = "Selecione uma opção válida para sexo."
        elif funcao and funcao not in PROFILE_FUNCTIONS:
            error = "Selecione uma função válida."
        elif status not in PROFILE_STATUSES:
            error = "Selecione um status válido."
        elif data_nascimento:
            try:
                birth_date = date.fromisoformat(data_nascimento)
            except ValueError:
                error = "Informe uma data de nascimento válida."
            else:
                if birth_date > date.today():
                    error = "A data de nascimento não pode estar no futuro."

        if error is None and (senha_atual or nova_senha or confirmar_senha):
            password_hash = get_user_password_hash(g.current_user["id"])
            if not senha_atual or not password_hash or not check_password_hash(password_hash, senha_atual):
                error = "A senha atual está incorreta."
            elif len(nova_senha) < 8 or len(nova_senha) > 128:
                error = "A nova senha deve ter entre 8 e 128 caracteres."
            elif nova_senha != confirmar_senha:
                error = "A confirmação da nova senha não confere."

        picture_upload = request.files.get("foto_perfil")
        remove_picture = request.form.get("remover_foto") == "on"
        new_picture = None
        if error is None and picture_upload and picture_upload.filename:
            try:
                new_picture = save_profile_picture(picture_upload, g.current_user["id"])
            except ValueError as picture_error:
                error = str(picture_error)

        if error:
            flash(error, "error")
            return redirect(url_for("perfil"))

        old_picture = g.current_user["foto_perfil"]
        if new_picture is not None:
            picture_value = new_picture
        elif remove_picture:
            picture_value = ""
        else:
            picture_value = None

        try:
            updated = update_user_profile(
                g.current_user["id"],
                nome,
                data_nascimento,
                sexo,
                bio,
                funcao,
                status,
                foto_perfil=picture_value,
                senha=nova_senha or None,
            )
        except DATABASE_ERRORS:
            remove_profile_picture(new_picture)
            raise

        if not updated:
            remove_profile_picture(new_picture)
            abort(404)
        if new_picture is not None or remove_picture:
            remove_profile_picture(old_picture)

        flash("Perfil atualizado.", "success")
        return redirect(url_for("perfil"))

    return render_template(
        "perfil.html",
        user=g.current_user,
        PROFILE_FUNCTIONS=PROFILE_FUNCTIONS,
        PROFILE_STATUSES=PROFILE_STATUSES,
        PROFILE_SEXES=PROFILE_SEXES,
        today=date.today().isoformat(),
    )


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    flash("Você saiu da sua conta.", "success")
    return redirect(url_for("login"))


@app.route('/cadastro')
@admin_required
def cadastro():
    return render_template("cadastro.html", event=None)


@app.route('/enviar-dados', methods=['POST'])
@admin_required
def salvarCadastro():
    values = event_form_values()
    error = validate_event(values)
    poll, poll_error = poll_form_values()
    error = error or poll_error
    if error:
        flash(error, "error")
        return redirect(url_for("painel_admin"))
    upload = request.files.get("imagem")
    imagem = None
    if upload and upload.filename:
        try:
            imagem = save_event_image(upload)
        except ValueError as image_error:
            flash(str(image_error), "error")
            return redirect(url_for("painel_admin"))
    try:
        create_event(**values, imagem=imagem or "", poll=poll)
    except DATABASE_ERRORS:
        remove_event_image(imagem)
        raise
    flash("Evento criado.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/eventos")
@login_required
def eventos():
    return render_template("eventos.html", events=list_events())


def system_assignments_with_photo_urls(assignments):
    weekday_names = (
        "segunda-feira",
        "terça-feira",
        "quarta-feira",
        "quinta-feira",
        "sexta-feira",
        "sábado",
        "domingo",
    )
    results = []
    for assignment in assignments:
        item = dict(assignment)
        photo = item.pop("participante_foto")
        item["participante_foto_url"] = image_url("profiles", photo) if photo else None
        assignment_date = date.fromisoformat(item["data_sorteio"])
        item["data_sorteio_formatada"] = (
            f"{weekday_names[assignment_date.weekday()]} "
            f"{assignment_date.strftime('%d/%m')}"
        )
        item["confirmations"] = [
            {
                **confirmation,
                "photo_url": (
                    image_url("profiles", confirmation["photo"])
                    if confirmation["photo"]
                    else None
                ),
            }
            for confirmation in item["confirmations"]
        ]
        results.append(item)
    return results


def catch_up_system_schedule():
    if not os.environ.get("VERCEL") or not system_schedule_needed():
        return
    run_system_scheduler(datetime.now(LOCAL_TIMEZONE))


@app.route("/sistema")
@login_required
def sistema():
    catch_up_system_schedule()
    enabled = system_is_enabled()
    assignments = []
    ranking = []
    if enabled:
        assignments = system_assignments_with_photo_urls(
            list_system_week_assignments()
        )
        for row in get_system_ranking():
            member = dict(row)
            photo = member.pop("foto_perfil")
            member["foto_url"] = image_url("profiles", photo) if photo else None
            ranking.append(member)
    return render_template(
        "sistema.html",
        system_enabled=enabled,
        assignments=assignments,
        assignment_signature="|".join(
            f"{item['id']}:{item['status']}:{item['confirmation_count']}"
            for item in assignments
        ),
        ranking=ranking,
        current_user_id=g.current_user["id"],
    )


@app.route("/sistema/atualizacoes")
@login_required
def atualizacoes_sistema():
    catch_up_system_schedule()
    response_data = {
        "enabled": system_is_enabled(),
        "week_assignment_signature": "",
        "notification": None,
    }
    if response_data["enabled"]:
        week_assignments = list_system_week_assignments()
        response_data["week_assignment_signature"] = "|".join(
            f"{item['id']}:{item['status']}:{item['confirmation_count']}"
            for item in week_assignments
        )
        response_data["notification"] = get_pending_system_notification(
            g.current_user["id"]
        )
    response = jsonify(response_data)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/sistema/designacoes/<int:assignment_id>/visualizada", methods=["POST"])
@login_required
def visualizar_designacao_sistema(assignment_id):
    if not system_is_enabled():
        abort(404)
    marked = mark_system_notification_seen(assignment_id, g.current_user["id"])
    return jsonify({"ok": marked})


@app.route("/sistema/designacoes/<int:assignment_id>/concluir", methods=["POST"])
@login_required
def concluir_designacao_sistema(assignment_id):
    if not system_is_enabled():
        abort(404)
    result = submit_system_completion(assignment_id, g.current_user["id"])
    if result == "submitted":
        flash("Conclusão registrada. Aguardando duas confirmações.", "success")
    else:
        flash("Esta missão não pode mais ser comprovada.", "error")
    return redirect(url_for("sistema"))


@app.route("/sistema/designacoes/<int:assignment_id>/confirmar", methods=["POST"])
@login_required
def confirmar_designacao_sistema(assignment_id):
    if not system_is_enabled():
        abort(404)
    result = confirm_system_proof(assignment_id, g.current_user["id"])
    messages = {
        "confirmed": ("Confirmação registrada.", "success"),
        "completed": ("Desafio confirmado! Os pontos foram para o ranking.", "success"),
        "already_confirmed": ("Você já confirmou esta missão.", "notice"),
        "unavailable": ("Esta missão não pode ser confirmada por você.", "error"),
    }
    message, category = messages[result]
    flash(message, category)
    return redirect(url_for("sistema"))


@app.route("/api/sistema/agendador")
def agendador_sistema():
    cron_secret = os.environ.get("CRON_SECRET", "")
    authorization = request.headers.get("Authorization", "")
    if not cron_secret or not secrets.compare_digest(
        authorization, f"Bearer {cron_secret}"
    ):
        abort(401)
    result = run_system_scheduler()
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/admin")
@admin_required
def painel_admin():
    poll_configurations = list_poll_configurations()
    return render_template(
        "admin.html",
        users=list_users(),
        events=attach_poll_configurations(list_events(), poll_configurations),
        notices=attach_poll_configurations(list_notices(), poll_configurations),
        is_master=g.current_user["papel"] == "mestre",
        system_challenges=list_system_challenges(),
        system_enabled=system_is_enabled(),
        show_system_test=not os.environ.get("VERCEL") and not os.environ.get("DATABASE_URL"),
    )


@app.route("/admin/sistema/ativar", methods=["POST"])
@admin_required
def alterar_estado_sistema():
    enabled_value = request.form.get("enabled")
    if enabled_value not in {"0", "1"}:
        abort(400, description="Estado do Sistema inválido.")
    enabled = enabled_value == "1"
    if enabled and system_user_count() < 3:
        flash("Cadastre pelo menos três participantes para haver duas confirmações.", "error")
    elif enabled and system_challenge_count() == 0:
        flash("Cadastre pelo menos um desafio antes de ativar o Sistema.", "error")
    else:
        set_system_enabled(enabled)
        if enabled:
            catch_up_system_schedule()
        flash(
            "Sistema ativado." if enabled else "Sistema desativado.",
            "success",
        )
    return redirect(url_for("painel_admin"))


@app.route("/admin/sistema/desafios", methods=["POST"])
@admin_required
def criar_desafio_sistema():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    points = request.form.get("points", type=int)
    error = None
    if not title or len(title) > 100:
        error = "Informe um título de até 100 caracteres."
    elif not description or len(description) > 1000:
        error = "Informe a missão e as regras (até 1000 caracteres)."
    elif points is None or not 1 <= points <= 100:
        error = "A pontuação deve ficar entre 1 e 100."

    if error:
        flash(error, "error")
    else:
        create_system_challenge(
            title, description, points, g.current_user["id"]
        )
        flash("Desafio adicionado ao banco.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/sistema/sorteio-teste", methods=["POST"])
@admin_required
def sortear_desafio_teste():
    if os.environ.get("VERCEL") or os.environ.get("DATABASE_URL"):
        abort(404)
    if not system_is_enabled():
        flash("Ative o sistema antes de executar um sorteio de teste.", "error")
    else:
        result = run_system_scheduler(force_test=True)
        if result["created"]:
            flash("Sorteio de teste criado; ele não soma pontos.", "success")
        elif result["reason"] == "already_drawn":
            flash("O sorteio de teste de hoje já foi criado.", "notice")
        else:
            flash("Não há participantes ou desafios disponíveis para sortear.", "error")
    return redirect(url_for("sistema"))


@app.route("/enquetes/<int:poll_id>", methods=["GET"])
@login_required
def obter_resultados_enquete(poll_id):
    return poll_results_response(poll_id)


@app.route("/enquetes/<int:poll_id>/votar", methods=["POST"])
@login_required
def votar_enquete(poll_id):
    option_id = request.form.get("option_id", type=int)
    if option_id is None or not cast_poll_vote(
        poll_id, option_id, g.current_user["id"]
    ):
        abort(400, description="Opção de enquete inválida.")
    return poll_results_response(poll_id)


@app.route("/admin/usuarios/criar", methods=["POST"])
@admin_required
def criar_usuario_admin():
    nome = request.form.get("nome", "").strip()
    usuario = request.form.get("usuario", "").strip().casefold()
    email = request.form.get("email", "").strip().casefold()
    senha = request.form.get("senha", "")
    confirmar_senha = request.form.get("confirmar_senha", "")
    requested_role = request.form.get("papel", "usuario")
    papel = requested_role if g.current_user["papel"] == "mestre" else "usuario"

    error = validate_user_fields(nome, usuario, email, senha, confirmar_senha)
    if error:
        flash(error, "error")
    elif papel not in {"usuario", "admin"}:
        flash("Papel de conta inválido.", "error")
    else:
        try:
            create_user(nome, usuario, email, senha, papel=papel)
        except INTEGRITY_ERRORS:
            flash("Esse usuário ou e-mail já está cadastrado.", "error")
        else:
            flash("Conta criada.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/usuarios/<int:user_id>/editar", methods=["POST"])
@admin_required
def editar_usuario_admin(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        abort(404)
    is_own_account = target["id"] == g.current_user["id"]
    if not is_own_account and not can_manage_user(g.current_user, target):
        abort(403)

    nome = request.form.get("nome", "").strip()
    usuario = request.form.get("usuario", "").strip().casefold()
    email = request.form.get("email", "").strip().casefold()
    senha = request.form.get("senha", "")
    confirmar_senha = request.form.get("confirmar_senha", "")
    if not senha and not confirmar_senha:
        senha = None
        confirmar_senha = None
    error = validate_user_fields(nome, usuario, email, senha, confirmar_senha)
    if error:
        flash(error, "error")
    else:
        try:
            updated = update_user(user_id, nome, usuario, email, senha)
        except INTEGRITY_ERRORS:
            flash("Esse usuário ou e-mail já está em uso.", "error")
        else:
            flash("Dados da conta atualizados." if updated else "Conta não encontrada.", "success" if updated else "error")
    return redirect(url_for("painel_admin"))


@app.route("/admin/usuarios/<int:user_id>/papel", methods=["POST"])
@master_required
def alterar_papel_usuario(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        abort(404)
    if target["papel"] == "mestre" or target["id"] == g.current_user["id"]:
        abort(403)
    papel = request.form.get("papel", "")
    if papel not in {"usuario", "admin"}:
        abort(400)
    update_user_role(user_id, papel)
    flash("Permissão atualizada.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/usuarios/<int:user_id>/excluir", methods=["POST"])
@admin_required
def excluir_usuario_admin(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        abort(404)
    if not can_manage_user(g.current_user, target):
        abort(403)
    if delete_user(user_id):
        remove_profile_picture(target["foto_perfil"])
    flash("Conta excluída.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/eventos/<int:event_id>/editar", methods=["GET", "POST"])
@admin_required
def editar_evento_admin(event_id):
    event = get_event(event_id)
    if event is None:
        abort(404)
    if request.method == "POST":
        values = event_form_values()
        error = validate_event(values)
        poll, poll_error = poll_form_values()
        error = error or poll_error
        if error:
            flash(error, "error")
            invalid_event = dict(event)
            invalid_event.update(values)
            invalid_event["poll"] = poll
            return render_template("cadastro.html", event=invalid_event), 400
        upload = request.files.get("imagem")
        new_image = None
        if upload and upload.filename:
            try:
                new_image = save_event_image(upload)
            except ValueError as image_error:
                flash(str(image_error), "error")
                invalid_event = dict(event)
                invalid_event.update(values)
                invalid_event["poll"] = poll
                return render_template("cadastro.html", event=invalid_event), 400

        if new_image:
            imagem = new_image
        elif request.form.get("remover_imagem") == "on":
            imagem = ""
        else:
            imagem = event["imagem"]

        try:
            updated = update_event(
                event_id, **values, imagem=imagem, poll=poll, update_poll=True
            )
        except DATABASE_ERRORS:
            remove_event_image(new_image)
            raise
        if not updated:
            remove_event_image(new_image)
            abort(404)
        if new_image or not imagem:
            remove_event_image(event["imagem"])
        flash("Evento atualizado.", "success")
        return redirect(url_for("painel_admin"))
    event_data = dict(event)
    event_data["poll"] = (
        get_poll_configuration(event["poll_id"]) if event["poll_id"] else None
    )
    return render_template("cadastro.html", event=event_data)


@app.route("/admin/eventos/<int:event_id>/excluir", methods=["POST"])
@admin_required
def excluir_evento_admin(event_id):
    event = get_event(event_id)
    if event is None:
        abort(404)
    if not delete_event(event_id):
        abort(404)
    remove_event_image(event["imagem"])
    flash("Evento excluído.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/avisos/criar", methods=["POST"])
@admin_required
def criar_aviso_admin():
    titulo = request.form.get("titulo", "").strip()
    mensagem = request.form.get("mensagem", "").strip()
    data = request.form.get("data", "").strip()
    poll, poll_error = poll_form_values()
    if not titulo or len(titulo) > 100:
        flash("Informe o título do aviso (até 100 caracteres).", "error")
    elif not mensagem or len(mensagem) > 1000:
        flash("Informe a mensagem do aviso (até 1000 caracteres).", "error")
    elif not data:
        flash("Informe a data do aviso.", "error")
    elif poll_error:
        flash(poll_error, "error")
    else:
        create_notice(titulo, mensagem, data, poll=poll)
        flash("Aviso publicado.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/avisos/<int:notice_id>/editar", methods=["POST"])
@admin_required
def editar_aviso_admin(notice_id):
    notice = get_notice(notice_id)
    if notice is None:
        abort(404)
    titulo = request.form.get("titulo", "").strip()
    mensagem = request.form.get("mensagem", "").strip()
    data = request.form.get("data", "").strip()
    poll, poll_error = poll_form_values()
    if not titulo or len(titulo) > 100:
        flash("Informe o título do aviso (até 100 caracteres).", "error")
    elif not mensagem or len(mensagem) > 1000:
        flash("Informe a mensagem do aviso (até 1000 caracteres).", "error")
    elif not data:
        flash("Informe a data do aviso.", "error")
    elif poll_error:
        flash(poll_error, "error")
    else:
        updated = update_notice(
            notice_id, titulo, mensagem, data, poll=poll, update_poll=True
        )
        if not updated:
            abort(404)
        flash("Aviso atualizado.", "success")
    return redirect(url_for("painel_admin"))


@app.route("/admin/avisos/<int:notice_id>/excluir", methods=["POST"])
@admin_required
def excluir_aviso_admin(notice_id):
    if get_notice(notice_id) is None or not delete_notice(notice_id):
        abort(404)
    flash("Aviso excluído.", "success")
    return redirect(url_for("painel_admin"))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == "create-master":
        create_master_from_terminal()
    else:
        app.run(debug=os.environ.get("FLASK_DEBUG") == "1")