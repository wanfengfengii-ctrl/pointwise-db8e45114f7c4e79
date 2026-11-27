import json


class Problem(Exception):
    def __init__(self, status, code, **details):
        super().__init__(code)
        self.status = status
        self.body = {'error': code, **details}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fields(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise Problem(400, 'invalid_fields', expected=sorted(names))
    return value


def identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        raise Problem(400, 'invalid_identifier', field=name)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise Problem(400, 'invalid_identifier', field=name) from error
    return value


def point(value, error_code):
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(type(coordinate) is not int for coordinate in value)):
        raise Problem(400, error_code)
    return tuple(value)
