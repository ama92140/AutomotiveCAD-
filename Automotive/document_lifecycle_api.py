# -*- coding: utf-8 -*-
"""CommandAPI du cycle de vie des documents Automotive (étape 17)."""

from __future__ import annotations

import json

try:
    from automotive_core import command_registry, errors
    from automotive_core.commands import BaseCommand, Result
    _CORE_OK = True
except ImportError:
    _CORE_OK = False


WORKBENCH = "Automotive"


class AuditDocumentHealthCommand(BaseCommand):
    name = "AUTO_AuditDocumentHealth"
    description = "Audite compatibilité, unicité et versions sans modifier le document"
    params_schema = {}

    def run(self, doc, sel=None, params=None):
        try:
            self.validate_params(params)
        except errors.UserInputError as exc:
            return Result(False, [], errors.handle(exc).message)
        if doc is None:
            return Result(False, [], "Aucun document actif")
        try:
            from document_lifecycle import audit_document_health
            return Result(True, [], json.dumps(audit_document_health(doc), ensure_ascii=False))
        except Exception as exc:
            return Result(False, [], errors.handle(exc).message)


class CreateRecoverySnapshotCommand(BaseCommand):
    name = "AUTO_CreateRecoverySnapshot"
    description = "Crée une copie FCStd locale et son manifeste SHA-256"
    params_schema = {"directory": {"type": "str", "default": ""}}

    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params)
            from document_lifecycle import create_recovery_snapshot
            data = create_recovery_snapshot(doc, values["directory"] or None)
            return Result(True, [], json.dumps(data, ensure_ascii=False))
        except Exception as exc:
            return Result(False, [], errors.handle(exc).message)


class MigrateDocumentSchemaCommand(BaseCommand):
    name = "AUTO_MigrateDocumentSchema"
    description = "Migre le document après copie locale de récupération"
    transaction_label = "Migrer schéma document Automotive"
    params_schema = {
        "create_snapshot": {"type": "bool", "default": True},
        "recovery_directory": {"type": "str", "default": ""},
    }

    def dry_run_report(self, doc, params, sel):
        from document_lifecycle import plan_document_migration
        plan = plan_document_migration(doc)
        creates = ["AutomotiveDocumentInfo"] if "create_document_info" in plan["actions"] else []
        modifies = [action.split(":", 1)[1] for action in plan["actions"]
                    if action.startswith("upgrade_vehicle:")]
        if "upgrade_document_schema" in plan["actions"]:
            modifies.append("AutomotiveDocumentInfo")
        elif modifies and "create_document_info" not in plan["actions"]:
            # L'historique de l'objet de métadonnées est aussi complété.
            modifies.append("AutomotiveDocumentInfo")
        return {"would_create": creates, "would_modify": modifies}

    def run(self, doc, sel=None, params=None):
        try:
            values = self.validate_params(params)
        except errors.UserInputError as exc:
            return Result(False, [], errors.handle(exc).message)
        if doc is None:
            return Result(False, [], errors.handle(RuntimeError("Aucun document actif")).message)
        from document_lifecycle import create_recovery_snapshot, plan_document_migration
        plan = plan_document_migration(doc)
        if not plan["can_migrate"]:
            return Result(False, [], errors.handle(RuntimeError(
                "Migration refusée : %s" % "; ".join(plan["audit"]["issues"]))).message)
        if not plan["actions"]:
            return Result(True, [], "Document déjà à jour ; aucune migration")
        snapshot = None
        if values["create_snapshot"]:
            try:
                snapshot = create_recovery_snapshot(
                    doc, values["recovery_directory"] or None)
            except Exception as exc:
                return Result(False, [], errors.handle(exc).message)
        result = super().run(doc, sel, values)
        if result.ok and snapshot:
            result.message += " ; récupération : %s" % snapshot["path"]
        return result

    def build(self, doc, sel, params):
        from document_lifecycle import migrate_document_in_place
        return migrate_document_in_place(doc)


def register():
    if not _CORE_OK:
        return
    entries = (
        (AuditDocumentHealthCommand(), ("document", "diagnostic"), (),
         ("lecture seule",)),
        (CreateRecoverySnapshotCommand(), ("document", "recovery"),
         ({"command": "AUTO_CreateRecoverySnapshot", "params": {}},),
         ("écrit une copie locale hors du document",)),
        (MigrateDocumentSchemaCommand(), ("document", "migration"),
         ({"command": "AUTO_MigrateDocumentSchema", "params": {"create_snapshot": True}},),
         ("modifie le schéma ; copie de récupération activée par défaut", "refuse les versions futures")),
    )
    for command, tags, examples, risks in entries:
        if not command_registry.is_registered(command.name):
            command_registry.register_headless(
                command, workbench=WORKBENCH, tags=tags,
                examples=examples, risks=risks)


register()
