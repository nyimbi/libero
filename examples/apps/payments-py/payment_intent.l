-source=payment_intent

!  A card payment, one dialog instance per payment, stored between requests.
!  The service loads a payment's state number, feeds one event, and saves the
!  new state, so a state is a promise about what happens next:
!    Processing        a call to the payment processor is owed
!    Requires-Action   waiting for the customer's 3-D Secure result (times out)
!  Modules decide and record; they never do network I/O.  The service's
!  worker does the calls and feeds the outcome back in as an event.

After-Init:
    (--) Ok                      -> Requires-Payment-Method

Requires-Payment-Method:
    (--) Method-Attached         -> Requires-Confirmation
          + Validate-Method
    (--) Cancel                  -> Canceled
          + Void-Intent
          + Send-Webhook

Requires-Confirmation:
    (--) Method-Attached         -> Requires-Confirmation
          + Validate-Method
    (--) Confirm                 -> Processing
          + Submit-To-Processor
    (--) Cancel                  -> Canceled
          + Void-Intent
          + Send-Webhook

Processing:
    (--) Authentication-Required -> Requires-Action
          + Open-Challenge
    (--) Authorised              -> Succeeded
          + Capture-Funds
          + Send-Webhook
    (--) Declined                -> Requires-Payment-Method
          + Record-Decline
          + Send-Webhook
    (--) Processor-Unavailable   -> Requires-Confirmation
          + Record-Processor-Error

Requires-Action:
    (--) Challenge-Passed        -> Processing
          + Submit-To-Processor
    (--) Challenge-Failed        -> Requires-Payment-Method
          + Record-Decline
          + Send-Webhook
    (--) Challenge-Timed-Out     -> Canceled
          + Void-Intent
          + Send-Webhook

Succeeded:
    (--) Refund-Requested        -> Succeeded
          + Create-Refund
          + Send-Webhook

Canceled:
