# -*- coding: utf-8 -*-
"""TransactionGuard : context manager unique de modification de document.

Stratégie : une action utilisateur = une transaction = une entrée d'undo.

    with TransactionGuard(doc, "Créer point de construction") as guard:
        obj = doc.addObject(...)
        ...
    if guard.failed:
        ...  # échec : document intact, événement déjà émis via ErrorManager

Complémentaire des « panel transactions » d'AdvancedSurface
(advanced_surface_core/transactions.py), qui gèrent le cycle preview/cleanup
des task panels : TransactionGuard couvre les actions atomiques sans panel.
"""

from __future__ import annotations

from typing import Optional, Set

from automotive_core import errors

# Documents (par Name) ayant un guard ouvert. Non thread-safe : FreeCAD
# exécute les commandes dans le thread principal, c'est suffisant.
_OPEN_GUARDS: Set[str] = set()


class TransactionGuard:
    """Encapsule openTransaction / commitTransaction / abortTransaction.

    - succès : commit + doc.recompute() (sauf recompute=False) ;
    - exception (Exception) : abort, ErrorManager.handle(), exception
      ABSORBÉE, `failed` = True, `event` = ErrorEvent émis ;
    - KeyboardInterrupt/SystemExit : abort puis PROPAGATION ;
    - imbrication sur le même document : InternalError levée par __enter__
      (bug de programmation, non absorbée).
    """

    def __init__(self, doc, label: str, recompute: bool = True):
        if doc is None:
            raise errors.InternalError("TransactionGuard : document manquant (None)")
        if not label or not str(label).strip():
            raise errors.InternalError("TransactionGuard : libellé de transaction vide")
        self.doc = doc
        self.label = str(label)
        self.recompute = recompute
        self.failed = False
        self.event: Optional[errors.ErrorEvent] = None

    def __enter__(self) -> "TransactionGuard":
        key = self.doc.Name
        if key in _OPEN_GUARDS:
            raise errors.InternalError(
                "Transaction imbriquée interdite sur le document '%s' "
                "(un TransactionGuard est déjà ouvert)" % key
            )
        _OPEN_GUARDS.add(key)
        try:
            self.doc.openTransaction(self.label)
        except BaseException:
            _OPEN_GUARDS.discard(key)
            raise
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if exc_type is None:
                self.doc.commitTransaction()
                if self.recompute:
                    self.doc.recompute()
                return False
            # Échec : le document doit revenir strictement à l'état antérieur.
            self.failed = True
            self.doc.abortTransaction()
            if not issubclass(exc_type, Exception):
                # KeyboardInterrupt, SystemExit… : ne jamais absorber.
                return False
            self.event = errors.get_error_manager().handle(exc)
            return True
        finally:
            _OPEN_GUARDS.discard(self.doc.Name)
