from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import select

from .auth import current_user, login_required, require_item_access, admin_required
from .extensions import db
from .models import InventoryItem, AuditLog

inventory = Blueprint("inventory", __name__)

_MAX_NAME_LENGTH = 160
_MAX_DESCRIPTION_LENGTH = 2000


def _parse_item_form(form_data):
    """Validate and normalize inventory item form input."""
    name = form_data.get("name", "").strip()
    description = form_data.get("description", "").strip()
    quantity_raw = form_data.get("quantity", "").strip()

    if not name:
        return None, "Item name is required."
    if len(name) > _MAX_NAME_LENGTH:
        return None, f"Item name must be at most {_MAX_NAME_LENGTH} characters."
    if len(description) > _MAX_DESCRIPTION_LENGTH:
        return None, f"Description must be at most {_MAX_DESCRIPTION_LENGTH} characters."

    try:
        quantity = int(quantity_raw)
    except ValueError:
        return None, "Quantity must be a valid whole number."

    if quantity < 0:
        return None, "Quantity must be zero or greater."

    return {"name": name, "description": description, "quantity": quantity}, None


def _user_items(user_id: int):
    return db.session.scalars(
        select(InventoryItem)
        .where(InventoryItem.owner_id == user_id)
        .order_by(InventoryItem.id.asc())
    ).all()


@inventory.get("/dashboard")
@login_required
def dashboard():
    """Render the authenticated user's inventory dashboard (own items only)."""
    user = current_user()
    return render_template("inventory/dashboard.html", user=user, items=_user_items(user.id))


@inventory.post("/items")
@login_required
def create_item():
    """Create a new inventory item bound to the authenticated session user."""
    user = current_user()
    parsed, error = _parse_item_form(request.form)
    if error:
        flash(error, "error")
        return (
            render_template("inventory/dashboard.html", user=user, items=_user_items(user.id)),
            400,
        )

    item = InventoryItem(
        owner_id=user.id,
        name=parsed["name"],
        description=parsed["description"],
        quantity=parsed["quantity"],
    )
    db.session.add(item)
    db.session.commit()
    flash("Inventory item created.", "success")
    return redirect(url_for("inventory.dashboard"))


@inventory.get("/items/<int:item_id>")
@login_required
def view_item(item_id: int):
    """View a single inventory item after enforcing ownership or admin access."""
    user = current_user()
    item = db.get_or_404(InventoryItem, item_id)
    require_item_access(user, item, "view_item")
    return render_template("inventory/item_detail.html", user=user, item=item)


@inventory.route("/items/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(item_id: int):
    """Edit an inventory item after enforcing ownership or admin access."""
    user = current_user()
    item = db.get_or_404(InventoryItem, item_id)
    require_item_access(user, item, "update_item")

    if request.method == "POST":
        parsed, error = _parse_item_form(request.form)
        if error:
            flash(error, "error")
            return render_template("inventory/item_edit.html", user=user, item=item), 400

        item.name = parsed["name"]
        item.description = parsed["description"]
        item.quantity = parsed["quantity"]
        db.session.commit()
        flash("Inventory item updated.", "success")
        return redirect(url_for("inventory.view_item", item_id=item.id))

    return render_template("inventory/item_edit.html", user=user, item=item)


@inventory.post("/items/<int:item_id>/delete")
@login_required
def delete_item(item_id: int):
    """Delete an inventory item after enforcing ownership or admin access."""
    user = current_user()
    item = db.get_or_404(InventoryItem, item_id)
    require_item_access(user, item, "delete_item")

    db.session.delete(item)
    db.session.commit()
    flash("Inventory item deleted.", "success")
    return redirect(url_for("inventory.dashboard"))


@inventory.get("/admin/")
@admin_required
def admin_dashboard():
    items = db.session.scalars(
        select(InventoryItem).
        order_by(InventoryItem.id.desc())
    ).all()
    logs = db.session.scalars(
        select(AuditLog).
        order_by(AuditLog.timestamp.desc())
    ).all()

    return render_template("admin/dashboard.html", user=current_user(), items=items, logs=logs)

@inventory.post("/admin/items/<int:item_id>/delete")
@admin_required
def admin_delete_item(item_id: int):
    item = db.get_or_404(InventoryItem, item_id)
    db.session.delete(item)
    db.session.commit()
    flash("Inventory item deleted.", "success")
    return redirect(url_for("inventory.admin_dashboard"))