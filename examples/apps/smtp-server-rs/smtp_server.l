-source=smtp_server

!  The server side of one SMTP connection (RFC 5321).  One dialog instance
!  runs per connection.  The input source turns each line the client sends
!  into a command event; the Check-* modules judge the arguments and raise
!  the outcome event, so the dialog holds the protocol's sequencing rules and
!  the code holds the syntax and policy.

After-Init:
    (--) Ok                    -> Connected
          + Send-Banner

Connected:
    (--) Ehlo                  -> Connected
          + Check-Greeting
    (--) Helo                  -> Connected
          + Check-Greeting
    (--) Greeting-Accepted     -> Greeted
          + Reset-Transaction
          + Send-Greeting
    (--) Greeting-Rejected     ->

Greeted:
    (--) Ehlo                  -> Greeted
          + Check-Greeting
    (--) Helo                  -> Greeted
          + Check-Greeting
    (--) Greeting-Accepted     -> Greeted
          + Reset-Transaction
          + Send-Greeting
    (--) Greeting-Rejected     ->
    (--) Auth                  -> Greeted
          + Begin-Auth
    (--) Auth-Continue         -> Awaiting-Credentials
    (--) Mail                  -> Greeted
          + Check-Sender
    (--) Sender-Accepted       -> Have-Sender
    (--) Sender-Rejected       -> Greeted
    (--) Rset                  -> Greeted
          + Reset-Transaction
          + Reply-Ok

Awaiting-Credentials:
    (--) Auth-Response         -> Greeted
          + Finish-Auth

Have-Sender:
    (--) Ehlo                  -> Have-Sender
          + Check-Greeting
    (--) Helo                  -> Have-Sender
          + Check-Greeting
    (--) Greeting-Accepted     -> Greeted
          + Reset-Transaction
          + Send-Greeting
    (--) Greeting-Rejected     ->
    (--) Rcpt                  -> Have-Sender
          + Check-Recipient
    (--) Recipient-Accepted    -> Have-Recipient
    (--) Recipient-Rejected    -> Have-Sender
    (--) Data                  -> Have-Sender
          + Reply-Need-Recipient
    (--) Rset                  -> Greeted
          + Reset-Transaction
          + Reply-Ok

Have-Recipient:
    (--) Ehlo                  -> Have-Recipient
          + Check-Greeting
    (--) Helo                  -> Have-Recipient
          + Check-Greeting
    (--) Greeting-Accepted     -> Greeted
          + Reset-Transaction
          + Send-Greeting
    (--) Greeting-Rejected     ->
    (--) Rcpt                  -> Have-Recipient
          + Check-Recipient
    (--) Recipient-Accepted    -> Have-Recipient
    (--) Recipient-Rejected    -> Have-Recipient
    (--) Data                  -> Receiving
          + Start-Data
          + Read-Message
    (--) Rset                  -> Greeted
          + Reset-Transaction
          + Reply-Ok

Receiving:
    (--) Message-Complete      -> Greeted
          + Deliver-Message
          + Reset-Transaction
    (--) Message-Too-Big       -> Greeted
          + Reply-Too-Big
          + Reset-Transaction

Defaults:
    (--) Noop                  ->
          + Reply-Ok
    (--) Rset                  ->
          + Reset-Transaction
          + Reply-Ok
    (--) Vrfy                  ->
          + Reply-Cannot-Verify
    (--) Unimplemented         ->
          + Reply-Not-Implemented
    (--) Unknown               ->
          + Reply-Unknown
    (--) Auth                  ->
          + Reply-Bad-Sequence
    (--) Mail                  ->
          + Reply-Bad-Sequence
    (--) Rcpt                  ->
          + Reply-Bad-Sequence
    (--) Data                  ->
          + Reply-Bad-Sequence
    (--) Quit                  ->
          + Reply-Bye
          + Terminate-The-Program
    (--) Timeout               ->
          + Reply-Timeout
          + Terminate-The-Program
    (--) Disconnect            ->
          + Terminate-The-Program
