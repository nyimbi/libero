-source=resumable_upload

!  A large file upload in chunks that survives a dropped connection.
!  Verify-Checksum raises either Checksum-Ok or Checksum-Bad.

After-Init:
    (--) Ok                  -> Idle

Idle:
    (--) Start               -> Creating-Session
          + Create-Upload-Session

Creating-Session:
    (--) Session-Created     -> Uploading
          + Send-Next-Chunk
    (--) Request-Failed      -> Failed
          + Report-Error

Uploading:
    (--) Chunk-Acknowledged  -> Uploading
          + Advance-Offset
          + Send-Next-Chunk
    (--) All-Chunks-Sent     -> Verifying
          + Verify-Checksum
    (--) Network-Lost        -> Waiting-For-Network
          + Remember-Offset
    (--) Pause               -> Paused
          + Remember-Offset
    (--) Cancel              -> Idle
          + Delete-Upload-Session

Waiting-For-Network:
    (--) Network-Restored    -> Uploading
          + Query-Server-Offset
          + Send-Next-Chunk
    (--) Cancel              -> Idle
          + Delete-Upload-Session

Paused:
    (--) Resume              -> Uploading
          + Query-Server-Offset
          + Send-Next-Chunk
    (--) Cancel              -> Idle
          + Delete-Upload-Session

Verifying:
    (--) Checksum-Ok         -> Complete
          + Finalise-Upload
    (--) Checksum-Bad        -> Uploading
          + Rewind-To-Start
          + Send-Next-Chunk

Complete:
    (--) Start               -> Creating-Session
          + Create-Upload-Session

Failed:
    (--) Start               -> Creating-Session
          + Create-Upload-Session

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
