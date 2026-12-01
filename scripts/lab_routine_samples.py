"""Shared sample selection and original placement for laboratory routine plans."""
from async_transport_domain import exact, ident, require


FIELDS = ('sample_id', 'vessel_id', 'rack_id', 'slot_id')


def sample_selection(rows):
    require(isinstance(rows, list) and bool(rows), 'A nonempty sample selection is required')
    selections = []
    for row in rows:
        exact(row, FIELDS, 'sample selection row')
        selections.append({field: ident(row[field]) for field in FIELDS})
    for fields in (('sample_id',), ('vessel_id',), ('rack_id', 'slot_id')):
        keys = {tuple(row[field] for field in fields) for row in selections}
        require(len(keys) == len(selections), 'Sample and vessel identities and original rack places must be unique')
    return selections
