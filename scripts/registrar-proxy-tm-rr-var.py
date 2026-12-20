import sys
import os
import KSR as KSR
from aux_classes import RedisDB

# Mandatory function - module initiation
def mod_init():
    KSR.info("===== from Python mod init\n")
    return kamailio()

class kamailio:
#    cls_counter = 0
    # Resume an approved conference admission
    def ksr_team_accept(self, msg):
        KSR.info("===== Team admission ACCEPTED\n")

        # Forward the original INVITE to SEMS
        KSR.pv.sets("$du", "sip:sems:5050")
        KSR.rr.record_route()

        if KSR.tm.t_relay() < 0:
            KSR.tm.t_reply(500, "Conference Relay Failed")

        return 1


    # Resume a rejected conference admission
    def ksr_team_reject(self, msg):
        KSR.info("===== Team admission REJECTED\n")

        # Reject the original INVITE
        KSR.tm.t_reply(403, "Forbidden")

        return 1
    # Mandatory function - Kamailio class initiation
    def __init__(self):
        KSR.info('===== kamailio.__init__\n')
        self.db = RedisDB("sipnet.redis")
        # Get the local domain value 
        self.local_domain = os.getenv("SIP_DOMAIN") or ""
        # Team conference room state
        self.team_room = self.local_domain + "_team_room"
        #Initializes the room as CLOSED only if the key does not already exist.
        if self.local_domain == "acme.operator":
            self.db.client.set(self.team_room, "CLOSED", nx=True)
        if self.db.exists(self.local_domain+"_counter"):
            KSR.info('===== Existing ' + self.local_domain+"_counter" + '\n')
        else:
            KSR.info('===== Creating ' + self.local_domain+"_counter" + '\n')
            self.db.seti(self.local_domain+"_counter", 0)

    # Mandatory function - Kamailio subprocesses
    def child_init(self, rank):
        KSR.info('===== kamailio.child_init(%d)\n' % rank)
        KSR.pv.seti("$avp(avp_counter)", 0)
        return 0

    # Function called foWr REQUEST messages received 
    def ksr_request_route(self, msg):
        # Working as a Registrar server
        if  (msg.Method == "REGISTER"):
            KSR.info("REGISTER R-URI: " + KSR.pv.get("$ru") + "\n")      # Obtaining values via Pseudo-variables (pv)
            KSR.info("            To: " + KSR.pv.get("$tu") +
                           " Contact: " + KSR.hdr.get("Contact") +"\n")  # Obtaining values via message header fields
            # Validate the user's domain
            if KSR.pv.get("$td") != self.local_domain:
                KSR.sl.send_reply(403, "Forbidden")
                return 1
            
            KSR.registrar.save('location', 0)                            # Calling Kamailio "registrar" module
            return 1

        # PIN verification
        if msg.Method == "MESSAGE" and KSR.pv.get("$rU") == "validar":
            # Validate destination domain
            if self.local_domain != "acme.operator" or KSR.pv.get("$rd") != self.local_domain:
                KSR.sl.send_reply(403, "Forbidden")
                return 1
            # Check message content type
            content_type = KSR.hdr.get("Content-Type") or ""
            KSR.info('===== KSR.hdr.get("Content-Type") '+ KSR.hdr.get("Content-Type") or "")
            KSR.info('===== content_type.split(";")[0].strip().lower() ' + content_type.split(";")[0].strip().lower())
            if content_type.split(";")[0].strip().lower() != "text/plain":
                KSR.sl.send_reply(415, "Unsupported Media Type")
                return 1
            # Extract the PIN
            pin = KSR.pv.get("$rb")
            # Validate the PIN
            if pin == "0000":
                KSR.sl.send_reply(200, "OK")
            else:
                KSR.sl.send_reply(403, "Forbidden")
            return 1
        # Working as a Redirect server
        if (msg.Method == "INVITE"):                      
            KSR.info("INVITE R-URI: " + KSR.pv.get("$ru") + "\n")
            KSR.info("        From: " + KSR.pv.get("$fu") +
                              " To: " + KSR.pv.get("$tu") +"\n")

            #Updating the INVITE counters
#            self.cls_counter = self.cls_counter + 1
            KSR.pv.seti("$avp(avp_counter)", KSR.pv.geti("$avp(avp_counter)") +1)
            KSR.pv.seti("$shv(shv_counter)", KSR.pv.geti("$shv(shv_counter)") +1)
            self.db.seti(self.local_domain+"_counter", 
                         self.db.geti(self.local_domain+"_counter") + 1)

            KSR.info("----   AVP counter: " + str(KSR.pv.geti("$avp(avp_counter)")) + "\n")
            KSR.info("----   SHV counter: " + str(KSR.pv.geti("$shv(shv_counter)")) + "\n")
            KSR.info("----   Redis counter: " + str(self.db.geti(self.local_domain+"_counter")) + '\n')

            # General conference room
            if (KSR.pv.get("$rU") == "common"
                    and KSR.pv.get("$rd") == "acme.operator"
                    and self.local_domain == "acme.operator"):

                KSR.info("===== General conference request\n")

                # Validate caller's domain
                if KSR.pv.get("$fd") != self.local_domain:
                    KSR.info("===== Unauthorized conference access\n")
                    KSR.sl.send_reply(403, "Forbidden")
                    return 1

                # Forward conference request to SEMS
                KSR.info("===== Forwarding request to SEMS\n")
                KSR.pv.sets("$du", "sip:sems:5050")
                KSR.rr.record_route()
                KSR.tm.t_relay()
                return 1

            # Team conference room
            if (KSR.pv.get("$rU") == "team"
                    and KSR.pv.get("$rd") == "acme.operator"
                    and self.local_domain == "acme.operator"):

                KSR.info("===== Team conference request\n")

                # Validate caller's domain
                if KSR.pv.get("$fd") != self.local_domain:
                    KSR.sl.send_reply(403, "Forbidden")
                    return 1

                # Identify the team leader
                if KSR.pv.get("$fU") == "leader":
                    KSR.info("===== Leader joining team room\n")

                    # Remember leader's pending call
                    call_id = KSR.pv.get("$ci")
                    pending_key = self.team_room + "_pending_" + call_id

                    self.db.client.set(pending_key, "INVITED", ex=480)

                    # Forward to SEMS
                    KSR.pv.sets("$du", "sip:sems:5050")
                    KSR.rr.record_route()
                    KSR.tm.t_relay()
                    return 1

                # Check team conference room state
                room_state = self.db.get(self.team_room)

                KSR.info("===== Team room state: " +
                         str(room_state) + "\n")

                # Room is closed
                if room_state != "OPEN":
                    KSR.info("===== Team conference room CLOSED\n")
                    KSR.sl.send_reply(404, "Not Found")
                    return 1

                # Room is open
                caller = KSR.pv.get("$fu")

                KSR.info("===== Team conference room OPEN\n")
                KSR.info("===== Admission requested by: " +
                         caller + "\n")

                # Retrieve the leader's registered contact
                leader_uri = "sip:leader@acme.operator"
                # Retrieve the active leader session
                leader_call = self.db.get(
                    self.team_room + "_leader_call"
                )

                if not leader_call:
                    KSR.sl.send_reply(404, "Leader Not Found")
                    return 1

                # Identify the leader's waiting admission slot
                waiting_key = self.team_room + "_waiting_" + leader_call

                result = KSR.registrar.reg_fetch_contacts(
                    "location", leader_uri, "leader"
                )

                if result < 0:
                    KSR.sl.send_reply(404, "Leader Not Found")
                    return 1

                leader_contact = KSR.pv.get("$(ulc(leader=>addr)[0])")

                KSR.registrar.reg_free_contacts("leader")

                if not leader_contact:
                    KSR.sl.send_reply(404, "Leader Not Found")
                    return 1

                KSR.info("===== Leader contact: " +
                         leader_contact + "\n")
                # Create the admission request key
                call_id = KSR.pv.get("$ci")
                admission_key = self.team_room + "_admission_" + call_id

                # Allow one pending decision per leader session
                reserved = self.db.client.set(
                    waiting_key,
                    admission_key,
                    nx=True,
                    ex=480
                )

                if not reserved:
                    KSR.info("===== Another admission is pending\n")
                    KSR.sl.send_reply(486, "Busy Here")
                    return 1

                # Suspend the member's INVITE transaction
                if KSR.tmx.t_suspend() < 0:
                    self.db.delete(waiting_key)
                    KSR.info("===== Failed to suspend transaction\n")
                    KSR.sl.send_reply(500, "Internal Server Error")
                    return 1

                # Retrieve transaction identifiers
                t_index = KSR.pv.get("$T(id_index)")
                t_label = KSR.pv.get("$T(id_label)")

                # Store pending admission details in Redis
                self.db.client.hset(admission_key, mapping={
                    "caller": caller,
                    "call_id": call_id,
                    "t_index": str(t_index),
                    "t_label": str(t_label),
                    "status": "WAITING"
                })

                # Expire the temporary record
                self.db.client.expire(admission_key, 480)

                KSR.info("===== INVITE transaction suspended\n")
                KSR.info("===== Transaction index: " +
                         str(t_index) + "\n")
                KSR.info("===== Transaction label: " +
                         str(t_label) + "\n")
                # Prepare admission notification
                notification = (
                    caller + " wants to join the team room.\n"
                    "Press # to accept or * to reject."
                )
                # Reset previous UAC request parameters
                KSR.pv.unset("$uac_req(all)")

                # Construct SIP MESSAGE
                KSR.pv.sets("$uac_req(method)", "MESSAGE")
                KSR.pv.sets("$uac_req(ruri)", leader_contact)
                KSR.pv.sets("$uac_req(furi)", "sip:team@acme.operator")
                KSR.pv.sets("$uac_req(turi)", leader_uri)
                KSR.pv.sets("$uac_req(hdrs)",
                            "Content-Type: text/plain\r\n")
                KSR.pv.sets("$uac_req(body)", notification)
                # Send notification to the leader
                if KSR.uac.uac_req_send() > 0:
                    KSR.info("===== Admission notification sent\n")
                else:
                    KSR.info("===== Failed to send notification\n")
                return 1

            # External domain routing
            if (KSR.pv.get("$td") != self.local_domain):
                KSR.rr.record_route()
                KSR.tm.t_relay()
                return 1

            if (KSR.pv.get("$td") == self.local_domain):  # Check if To domain is local
                if (KSR.registrar.lookup("location") == 1):   # Check if registered
                    KSR.info("  lookup changed R-URI to : " + KSR.pv.get("$ru") +"\n")
                    KSR.rr.record_route()  # Add Record-Route header
                    KSR.tm.t_relay()   # Forwarding using transaction mode
                    return 1
                else:
                    KSR.sl.send_reply(404, "Not found")
                    return 1

        if (msg.Method == "ACK"):

            KSR.info("ACK R-URI: " + KSR.pv.get("$ru") + "\n")

            # Process Record-Route headers
            KSR.rr.loose_route()

            # Retrieve the Call-ID
            call_id = KSR.pv.get("$ci")
            pending_key = self.team_room + "_pending_" + call_id

            # Check whether this ACK belongs to the team leader
            if (self.local_domain == "acme.operator"
                    and KSR.pv.get("$fU") == "leader"
                    and self.db.get(pending_key) == "ACCEPTED"):

                # Forward ACK to SEMS
                if KSR.tm.t_relay() > 0:
                    # Open the team conference room
                    self.db.set(self.team_room, "OPEN")

                    # Store the leader's Call-ID
                    self.db.set(self.team_room + "_leader_call", call_id)

                    # Remove the temporary pending record
                    self.db.delete(pending_key)

                    KSR.info("===== Team conference room OPEN\n")

                return 1

            # Existing ACK handling for other calls
            KSR.registrar.lookup("location")
            KSR.tm.t_relay()
            return 1

        if (msg.Method == "BYE"):
            KSR.info("BYE R-URI: " + KSR.pv.get("$ru") + "\n")
            KSR.rr.loose_route()    # In case there are Record-Route headers
            KSR.registrar.lookup("location")
            KSR.tm.t_relay()
            return 1

        if (msg.Method == "CANCEL"):
            KSR.info("CANCEL R-URI: " + KSR.pv.get("$ru") + "\n")
            KSR.rr.loose_route()    # In case there are Record-Route headers
            KSR.registrar.lookup("location")
            KSR.tm.t_relay()
            return 1

        # Handle leader's keypad decision
        if msg.Method == "INFO":

            KSR.info("===== SIP INFO received\n")

            # Retrieve leader's active conference Call-ID
            leader_call = self.db.get(
                self.team_room + "_leader_call"
            )

            call_id = KSR.pv.get("$ci")

            # Validate leader's conference session
            if (self.local_domain != "acme.operator"
                    or KSR.pv.get("$fU") != "leader"
                    or KSR.pv.get("$fd") != self.local_domain
                    or not leader_call
                    or call_id != leader_call
                    or self.db.get(self.team_room) != "OPEN"):

                KSR.sl.send_reply(403, "Forbidden")
                return 1

            # Validate DTMF content type
            content_type = KSR.hdr.get("Content-Type") or ""

            if content_type.split(";")[0].strip().lower() != "application/dtmf-relay":
                KSR.sl.send_reply(415, "Unsupported Media Type")
                return 1

            # Retrieve SIP INFO body
            body = KSR.pv.get("$rb") or ""

            # Extract keypad signal
            signal = ""

            for line in body.splitlines():
                name, separator, value = line.partition("=")

                if separator and name.strip().lower() == "signal":
                    signal = value.strip()
                    break

            # Validate the keypad decision
            if signal not in ("#", "*"):
                KSR.sl.send_reply(400, "Invalid Signal")
                return 1

            # Create an INFO transaction
            if KSR.tm.t_newtran() <= 0:
                return 1

            # Retrieve the leader's waiting admission slot
            waiting_key = self.team_room + "_waiting_" + leader_call
            admission_key = self.db.get(waiting_key)

            if not admission_key:
                KSR.info("===== No admission request waiting\n")
                KSR.tm.t_reply(481, "No Pending Admission")
                return 1

            # Retrieve the suspended INVITE details
            admission = self.db.client.hgetall(admission_key)

            if not admission or admission.get("status") != "WAITING":
                KSR.info("===== Invalid or expired admission\n")
                KSR.tm.t_reply(481, "No Pending Admission")
                return 1

            # Retrieve transaction identifiers
            t_index = int(admission["t_index"])
            t_label = int(admission["t_label"])

            # Identify the leader's decision
            if signal == "#":
                KSR.info("===== Leader pressed # - ACCEPT\n")
                callback = "ksr_team_accept"

            else:
                KSR.info("===== Leader pressed * - REJECT\n")
                callback = "ksr_team_reject"

            # Prevent duplicate admission decisions
            claimed = self.db.client.eval(
                """
                if redis.call('GET', KEYS[1]) == KEYS[2]
                   and redis.call('HGET', KEYS[2], 'status') == 'WAITING'
                then
                    redis.call('HSET', KEYS[2], 'status', 'PROCESSING')
                    return 1
                end
                return 0
                """,
                2, waiting_key, admission_key
            )

            if not claimed:
                KSR.tm.t_reply(481, "No Pending Admission")
                return 1

            # Resume the original suspended INVITE
            result = KSR.tmx.t_continue(
                t_index, t_label, callback
            )

            if result < 0:
                KSR.info("===== Failed to resume INVITE\n")
                KSR.tm.t_reply(500, "Transaction Resume Failed")
                return 1

            # Remove completed admission records
            self.db.client.eval(
                """
                if redis.call('GET', KEYS[1]) == KEYS[2] then
                    redis.call('DEL', KEYS[1])
                end
                redis.call('DEL', KEYS[2])
                return 1
                """,
                2, waiting_key, admission_key
            )

            # Acknowledge the leader's INFO
            KSR.tm.t_reply(200, "OK")
            return 1
        # If this part is reached then Method is not allowed
        KSR.sl.send_reply(403, "Forbiden method")
        return 1

    # Function called for REPLY messages received
    def ksr_reply_route(self, msg):
        KSR.info("===== response - from kamailio python script\n")
        # Check successful leader conference establishment
        if (KSR.pv.get("$rm") == "INVITE"
                and str(KSR.pv.get("$rs")) == "200"
                and self.local_domain == "acme.operator"):

            # Retrieve the Call-ID
            call_id = KSR.pv.get("$ci")
            pending_key = self.team_room + "_pending_" + call_id

            # Check whether this is the leader's pending call
            if self.db.get(pending_key) == "INVITED":

                self.db.client.set(pending_key, "ACCEPTED", ex=120)

                KSR.info("===== SEMS accepted leader's call\n")

        # Team conference termination
        if (KSR.pv.get("$rm") == "BYE"
                and str(KSR.pv.get("$rs")) == "200"
                and self.local_domain == "acme.operator"):

            # Retrieve the terminating call's Call-ID
            call_id = KSR.pv.get("$ci")
            leader_key = self.team_room + "_leader_call"

            # Close the room only if the leader leaves
            closed = self.db.client.eval(
                """
                if redis.call('GET', KEYS[1]) == ARGV[1] then
                    redis.call('SET', KEYS[2], 'CLOSED')
                    redis.call('DEL', KEYS[1])
                    return 1
                end
                return 0
                """,
                2, leader_key, self.team_room, call_id
            )

            if closed == 1:
                KSR.info("===== Team leader disconnected\n")
                KSR.info("===== Team conference room CLOSED\n")

            else:
                KSR.info("===== Non-leader or unrelated call ended\n")

        KSR.info("      Status is:" + str(KSR.pv.get("$rs")) + "\n")
#        KSR.info("---- Class counter: " + str(self.cls_counter))
        KSR.info("----   AVP counter: " + str(KSR.pv.geti("$avp(avp_counter)")) + "\n")
        KSR.info("----   SHV counter: " + str(KSR.pv.geti("$shv(shv_counter)")) + "\n")
        KSR.info("----   Redis counter: " + str(self.db.geti(self.local_domain+"_counter")) + '\n')
        return 1

    # Function called for messages sent/transit
    def ksr_onsend_route(self, msg):
        KSR.info("===== onsend route - from kamailio python script\n")
        KSR.info("      %s\n" %(msg.Type))
        return 1

    # Special function for INVITE methods (on failure)
    def ksr_failure_route_INVITE(self, msg):
        KSR.info("===== INVITE failure route - from kamailio python script\n")
        return 1
