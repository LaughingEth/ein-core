PY ?= python3
test:
	$(PY) tests/test_core.py
snap:
	@test -n "$(DB)" || (echo "usage: make snap DB=path/to.db" && exit 2)
	$(PY) core/dbmesh.py snap "$(DB)"
verify-db:
	@test -n "$(BRICK)" || (echo "usage: make verify-db BRICK=path.db" && exit 2)
	$(PY) core/dbmesh.py verify "$(BRICK)"
