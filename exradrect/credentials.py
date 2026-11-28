"""Write encrypted credentials without overwriting or leaving partial files."""
import json
import os
from pathlib import Path
from .platform_win import protect


def save_credential(path, payload):
    path = Path(path)
    encrypted = protect(json.dumps(payload).encode())
    # Encryption must succeed before any destination file is created.
    file = path.open('xb')
    try:
        with file:
            file.write(encrypted)
            file.flush()
            os.fsync(file.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def invite_to_file(client, path, name, role):
    path = Path(path)
    if path.exists():
        raise FileExistsError('Файл доступа уже существует. Выберите новое имя.')
    protect(b'preflight')
    result = client.call('invite', name=name, role=role)
    try:
        save_credential(path, result)
    except Exception as failure:
        try:
            client.call('revoke', member_id=result['member_id'])
        except Exception:
            raise RuntimeError('Не удалось сохранить ключ и подтвердить отзыв доступа. '
                               'Отзовите участника '+result['member_id']+' через список участников.') from None
        raise RuntimeError('Не удалось сохранить ключ. Доступ созданного участника отозван.') from failure
    return {key:value for key,value in result.items() if key != 'token'}
