-source=payment_intent

!  The life of a card payment in the style of a payment-intent API:
!  collect a method, confirm, maybe authenticate (3-D Secure), settle.

After-Init:
    (--) Ok                  -> Requires-Payment-Method

Requires-Payment-Method:
    (--) Method-Attached     -> Requires-Confirmation
          + Validate-Method
    (--) Cancel              -> Canceled
          + Void-Intent

Requires-Confirmation:
    (--) Confirm             -> Processing
          + Submit-To-Processor
    (--) Method-Attached     -> Requires-Confirmation
          + Validate-Method
    (--) Cancel              -> Canceled
          + Void-Intent

Processing:
    (--) Authentication-Required -> Requires-Action
          + Open-Challenge
    (--) Authorised          -> Succeeded
          + Capture-Funds
          + Send-Webhook
    (--) Declined            -> Requires-Payment-Method
          + Record-Decline
          + Send-Webhook

Requires-Action:
    (--) Challenge-Passed    -> Processing
          + Submit-To-Processor
    (--) Challenge-Failed    -> Requires-Payment-Method
          + Record-Decline
    (--) Challenge-Timed-Out -> Canceled
          + Void-Intent

Succeeded:
    (--) Refund-Requested    -> Succeeded
          + Create-Refund

Canceled:

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
