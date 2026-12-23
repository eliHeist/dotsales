"""Small route registrar matching the scaffold's view decorator convention."""

from django.urls import include, path


class Registrar:
    def __init__(self):
        self.patterns = []

    def route(self, route, name):
        def register(view):
            self.patterns.append(path(route, view, name=name))
            return view

        return register

    def include(self, prefix, router, namespace):
        self.patterns.append(path(prefix, include((router.patterns, namespace))))
