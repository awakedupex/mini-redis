from typing import Callable, Dict, List

from .protocol import ok, error, bulk_string, integer
from .store import Store


COMMANDS: Dict[str, Callable] = {}


def register(cmd: str):
    def wrapper(f):
        COMMANDS[cmd] = f
        return f
    return wrapper


@register("PING")
def handle_ping(args: List[str], store: Store) -> bytes:
    if len(args) > 0:
        return error("PING command takes no arguments")
    return b"+PONG\r\n"


@register("SET")
def handle_set(args: List[str], store: Store) -> bytes:
    if len(args) < 2:
        return error("wrong number of arguments for 'SET' command")
    key = args[0]
    value = args[1]
    ttl = None
    if len(args) == 4:
        if args[2].upper() == "EX":
            try:
                ttl = int(args[3])
            except ValueError:
                return error("value is not an integer or out of range")
        else:
            return error("syntax error")
    elif len(args) > 2:
        return error("syntax error")
    store.set(key, value, ttl)
    return ok()


@register("GET")
def handle_get(args: List[str], store: Store) -> bytes:
    if len(args) != 1:
        return error("wrong number of arguments for 'GET' command")
    value = store.get(args[0])
    return bulk_string(value)


@register("DEL")
def handle_del(args: List[str], store: Store) -> bytes:
    if len(args) < 1:
        return error("wrong number of arguments for 'DEL' command")
    count = 0
    for key in args:
        if store.delete(key):
            count += 1
    return integer(count)


@register("EXPIRE")
def handle_expire(args: List[str], store: Store) -> bytes:
    if len(args) != 2:
        return error("wrong number of arguments for 'EXPIRE' command")
    try:
        seconds = int(args[1])
    except ValueError:
        return error("value is not an integer or out of range")
    result = store.expire(args[0], seconds)
    return integer(1 if result else 0)


@register("TTL")
def handle_ttl(args: List[str], store: Store) -> bytes:
    if len(args) != 1:
        return error("wrong number of arguments for 'TTL' command")
    return integer(store.ttl(args[0]))


@register("SAVE")
def handle_save(args: List[str], store: Store) -> bytes:
    if len(args) > 0:
        return error("SAVE command takes no arguments")
    store.save()
    return ok()
