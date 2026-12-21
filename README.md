# ConferenceControl 2.0


| Variable | What it reads | Example |
| --- | --- | --- |
| `$ru` | Current Request URI in the first line | `sip:team@acme.operator` |
| `$rU` | Request URI username, used to identify a room | `team` |
| `$rd` | Request URI domain | `acme.operator` |
| `$fu` | From URI, used in the leader’s notification | `sip:alice@acme.operator` |
| `$fU` | From username, checked against `leader` | `alice` |
| `$fd` | From domain, checked for conference access | `acme.operator` |
| `$tu` | To URI, the logical recipient | `sip:team@acme.operator` |
| `$tU` | To username | `team` |
| `$td` | To domain, used for registration and ordinary call routing | `acme.operator` |
| `$du` | Next hop explicitly selected by the proxy | `sip:sems:5050` after conference routing |
| `$rm` | SIP request method. On replies Kamailio reads the method from CSeq. | `INVITE` |
| `$rs` | SIP response status code, available on replies | `200` |
| `$ci` | Call-ID shared by related SIP messages | `alice-call-123` |
| `$rb` | Message body | SDP in an INVITE, a PIN in MESSAGE, or `Signal=#` and a duration in INFO |

### Why do we need $ru, $tu and $du?

For a direct call, Alice initially sends both `$ru` and `$tu` as `sip:bob@acme.operator`. A successful `registrar.lookup("location")` can rewrite `$ru` to Bob’s registered contact, for example `sip:bob@172.23.0.8:5090`. The To URI stays `sip:bob@acme.operator`.

For a conference, Kamailio keeps the room name in `$ru` and sets `$du` to `sip:sems:5050`. SEMS can then identify the room from the original request. The IP addresses in these examples can change when containers restart.

```python
caller = KSR.pv.get("$fu")              # sip:alice@acme.operator
room = KSR.pv.get("$rU")                # team
KSR.pv.sets("$du", "sip:sems:5050")     # choose the next hop
```

### Transaction, notification and counter variables

| Expression | Meaning in this project |
| --- | --- |
| `$T(id_index)`, `$T(id_label)` | Together identify the Kamailio transaction suspended by `t_suspend()`. The INFO handler passes them to `t_continue()` to resume Alice’s INVITE. |
| `$(ulc(leader=>addr)[0])` | First registered contact retrieved by `reg_fetch_contacts()` for the leader. |
| `$uac_req(method)`, `$uac_req(ruri)` | Method and destination of the new MESSAGE sent to the leader’s contact. |
| `$uac_req(furi)`, `$uac_req(turi)` | Sender and recipient identities in the notification. |
| `$uac_req(hdrs)`, `$uac_req(body)` | Extra headers and text of the notification. `KSR.pv.unset("$uac_req(all)")` resets the fields before reuse. |
| `$avp(avp_counter)` | Attribute-value pair used in message and transaction processing. It is unsuitable for a global total. |
| `$shv(shv_counter)` | Shared integer across workers of the same Kamailio instance. Initialised in [app.cfg](scripts/app.cfg). |
| `self.local_domain` | Python value read from the container’s `SIP_DOMAIN` environment variable. |

Use `KSR.pv.get()` to read a value, `geti()` to read an integer, `sets()` to write a string and `seti()` to write an integer. `KSR.hdr.get("Content-Type")` reads a header directly. See the [Kamailio 6.0 pseudo-variable reference](https://www.kamailio.org/wikidocs/cookbooks/6.0.x/pseudovariables/).
