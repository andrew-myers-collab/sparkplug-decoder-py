"""Parse Sparkplug B topic names."""
from dataclasses import dataclass

from .gotext import jstr, quote

NAMESPACE = "spBv1.0"
NODE_TYPES = ("NBIRTH", "NDEATH", "NDATA", "NCMD")
DEVICE_TYPES = ("DBIRTH", "DDEATH", "DDATA", "DCMD")


class TopicError(ValueError):
    """The text is the reason the topic is not valid."""


@dataclass
class Topic:
    group: str = ""
    type: str = ""
    edge: str = ""
    device: str = ""
    host: str = ""

    def node(self):
        return self.group + "/" + self.edge

    def to_json(self):
        """Parts as compact JSON with keys in a fixed order."""
        out = '{"namespace":"%s","type":%s' % (NAMESPACE, jstr(self.type))
        if self.type == "STATE":
            return out + ',"host":' + jstr(self.host) + "}"
        out = '{"namespace":"%s","group":%s,"type":%s,"edge":%s' % (
            NAMESPACE, jstr(self.group), jstr(self.type), jstr(self.edge))
        if self.device:
            out += ',"device":' + jstr(self.device)
        return out + "}"


def _check_id(what, ident):
    if ident == "":
        raise TopicError("%s ID is empty" % what)
    if "+" in ident or "#" in ident:
        raise TopicError("%s ID %s holds + or #" % (what, quote(ident)))


def parse(s):
    """Parse a topic name. Raises TopicError with the reason."""
    parts = s.split("/")
    if parts[0] != NAMESPACE:
        raise TopicError("namespace %s is not %s" % (quote(parts[0]), NAMESPACE))
    if len(parts) >= 2 and parts[1] == "STATE":
        if len(parts) != 3:
            raise TopicError("STATE topic must be spBv1.0/STATE/<host>")
        _check_id("host", parts[2])
        return Topic(type="STATE", host=parts[2])
    if len(parts) < 4 or len(parts) > 5:
        raise TopicError("topic has %d levels, want 4 or 5" % len(parts))
    t = Topic(group=parts[1], type=parts[2], edge=parts[3])
    is_node, is_device = t.type in NODE_TYPES, t.type in DEVICE_TYPES
    if not is_node and not is_device:
        raise TopicError("unknown message type %s" % quote(t.type))
    if is_device and len(parts) != 5:
        raise TopicError("%s topic needs a device ID" % t.type)
    if is_node and len(parts) != 4:
        raise TopicError("%s topic must not have a device ID" % t.type)
    _check_id("group", t.group)
    _check_id("edge node", t.edge)
    if len(parts) == 5:
        t.device = parts[4]
        _check_id("device", t.device)
    return t
