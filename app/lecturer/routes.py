from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from ..auth.decorators import role_required
from ..extensions import db
from ..models import ROLE_LECTURER, ROLE_STUDENT, Classroom, Enrollment, User
from ..services.students import (
    ValidationError,
    create_student,
    enroll,
    find_student_by_code,
    import_students_csv,
    validate_class,
)

bp = Blueprint("lecturer", __name__, url_prefix="/lecturer")

lecturer_only = role_required(ROLE_LECTURER)


def own_class_or_404(class_id: int) -> Classroom:
    """GV chỉ được thao tác trên lớp của chính mình; lớp của người khác coi như không tồn tại."""
    classroom = db.session.get(Classroom, class_id)
    if classroom is None or classroom.lecturer_id != current_user.id:
        abort(404)
    return classroom


# ---------------------------------------------------------------- Lớp học

@bp.get("/")
@lecturer_only
def dashboard():
    classes = db.session.execute(
        db.select(Classroom).filter_by(lecturer_id=current_user.id).order_by(Classroom.code)
    ).scalars().all()
    return render_template("lecturer/dashboard.html", classes=classes)


@bp.route("/classes/new", methods=["GET", "POST"])
@lecturer_only
def class_new():
    form = {"code": "", "name": ""}
    if request.method == "POST":
        form = {"code": request.form.get("code", ""), "name": request.form.get("name", "")}
        try:
            code, name = validate_class(form["code"], form["name"])
        except ValidationError as exc:
            flash(str(exc), "danger")
            return render_template("lecturer/class_form.html", form=form, classroom=None), 400
        classroom = Classroom(code=code, name=name, lecturer_id=current_user.id)
        db.session.add(classroom)
        db.session.commit()
        flash(f"Đã tạo lớp {code}.", "success")
        return redirect(url_for("lecturer.class_detail", class_id=classroom.id))
    return render_template("lecturer/class_form.html", form=form, classroom=None)


@bp.route("/classes/<int:class_id>/edit", methods=["GET", "POST"])
@lecturer_only
def class_edit(class_id: int):
    classroom = own_class_or_404(class_id)
    form = {"code": classroom.code, "name": classroom.name}
    if request.method == "POST":
        form = {"code": request.form.get("code", ""), "name": request.form.get("name", "")}
        try:
            classroom.code, classroom.name = validate_class(form["code"], form["name"], exclude_id=classroom.id)
        except ValidationError as exc:
            flash(str(exc), "danger")
            return render_template("lecturer/class_form.html", form=form, classroom=classroom), 400
        db.session.commit()
        flash("Đã cập nhật lớp.", "success")
        return redirect(url_for("lecturer.class_detail", class_id=classroom.id))
    return render_template("lecturer/class_form.html", form=form, classroom=classroom)


@bp.post("/classes/<int:class_id>/delete")
@lecturer_only
def class_delete(class_id: int):
    classroom = own_class_or_404(class_id)
    if classroom.sessions:
        flash("Lớp đã có phiên điểm danh nên không thể xóa (để bảo toàn dữ liệu điểm danh).", "warning")
        return redirect(url_for("lecturer.class_detail", class_id=class_id))
    db.session.delete(classroom)
    db.session.commit()
    flash(f"Đã xóa lớp {classroom.code}.", "success")
    return redirect(url_for("lecturer.dashboard"))


@bp.get("/classes/<int:class_id>")
@lecturer_only
def class_detail(class_id: int):
    classroom = own_class_or_404(class_id)
    return render_template("lecturer/class_detail.html", classroom=classroom)


# ---------------------------------------------------------------- SV trong lớp

@bp.post("/classes/<int:class_id>/students/add")
@lecturer_only
def class_add_student(class_id: int):
    classroom = own_class_or_404(class_id)
    code = request.form.get("student_code", "")
    student = find_student_by_code(code)
    if student is None:
        flash(f"Không tìm thấy sinh viên có MSSV {code.strip().upper()}.", "danger")
    elif enroll(classroom, student):
        db.session.commit()
        flash(f"Đã thêm {student.full_name} vào lớp.", "success")
    else:
        flash(f"{student.full_name} đã có trong lớp.", "info")
    return redirect(url_for("lecturer.class_detail", class_id=class_id))


@bp.post("/classes/<int:class_id>/students/<int:student_id>/remove")
@lecturer_only
def class_remove_student(class_id: int, student_id: int):
    own_class_or_404(class_id)
    enrollment = db.session.get(Enrollment, (class_id, student_id))
    if enrollment is None:
        abort(404)
    db.session.delete(enrollment)
    db.session.commit()
    flash("Đã xóa sinh viên khỏi lớp.", "success")
    return redirect(url_for("lecturer.class_detail", class_id=class_id))


@bp.post("/classes/<int:class_id>/students/import")
@lecturer_only
def class_import_students(class_id: int):
    classroom = own_class_or_404(class_id)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        flash("Hãy chọn file CSV.", "warning")
        return redirect(url_for("lecturer.class_detail", class_id=class_id))
    try:
        text = upload.read().decode("utf-8-sig")
        result = import_students_csv(classroom, text)
    except UnicodeDecodeError:
        db.session.rollback()
        flash("File phải được mã hóa UTF-8.", "danger")
        return redirect(url_for("lecturer.class_detail", class_id=class_id))
    except ValidationError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("lecturer.class_detail", class_id=class_id))
    db.session.commit()
    return render_template("lecturer/import_result.html", classroom=classroom, result=result)


# ---------------------------------------------------------------- Tài khoản SV

@bp.get("/students")
@lecturer_only
def students():
    q = request.args.get("q", "").strip()
    stmt = db.select(User).filter_by(role=ROLE_STUDENT).order_by(User.student_code)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(User.student_code.ilike(like) | User.full_name.ilike(like) | User.username.ilike(like))
    return render_template("lecturer/students.html", students=db.session.execute(stmt).scalars().all(), q=q)


@bp.route("/students/new", methods=["GET", "POST"])
@lecturer_only
def student_new():
    form = {"username": "", "full_name": "", "student_code": ""}
    if request.method == "POST":
        form = {k: request.form.get(k, "") for k in form}
        try:
            student = create_student(password=request.form.get("password", ""), **form)
        except ValidationError as exc:
            flash(str(exc), "danger")
            return render_template("lecturer/student_form.html", form=form), 400
        db.session.commit()
        flash(f"Đã tạo tài khoản sinh viên {student.username}.", "success")
        return redirect(url_for("lecturer.students"))
    return render_template("lecturer/student_form.html", form=form)


# Đăng ký các route phiên điểm danh (B4) trên cùng blueprint.
from . import sessions  # noqa: E402,F401
