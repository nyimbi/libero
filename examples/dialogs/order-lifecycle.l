-source=order_lifecycle

!  An online order from cart to delivery, with cancellation and refund.

After-Init:
    (--) Ok                  -> Cart

Cart:
    (--) Add-Item            -> Cart
          + Add-To-Cart
    (--) Remove-Item         -> Cart
          + Remove-From-Cart
    (--) Checkout            -> Awaiting-Payment
          + Reserve-Stock
          + Create-Payment-Request
    (--) Abandon             -> Cancelled
          + Release-Stock

Awaiting-Payment:
    (--) Payment-Succeeded   -> Paid
          + Record-Payment
          + Send-Receipt
    (--) Payment-Failed      -> Awaiting-Payment
          + Notify-Payment-Failed
    (--) Cancel              -> Cancelled
          + Release-Stock

Paid:
    (--) Pick-Started        -> Fulfilling
          + Assign-Picker
    (--) Cancel              -> Refunding
          + Release-Stock
          + Issue-Refund

Fulfilling:
    (--) Shipped             -> In-Transit
          + Send-Tracking-Email
    (--) Cancel              -> Refunding
          + Return-To-Shelf
          + Issue-Refund

In-Transit:
    (--) Delivered           -> Delivered
          + Send-Delivery-Email
    (--) Delivery-Failed     -> Refunding
          + Issue-Refund

Delivered:
    (--) Return-Requested    -> Refunding
          + Create-Return-Label

Refunding:
    (--) Refund-Completed    -> Refunded
          + Send-Refund-Email

Refunded:

Cancelled:

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
