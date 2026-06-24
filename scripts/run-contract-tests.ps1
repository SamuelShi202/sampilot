$ErrorActionPreference = 'Stop'
$results = @()

function Add-Result {
    param(
        [string]$Name,
        [bool]$Pass,
        [string]$Detail
    )
    $script:results += [pscustomobject]@{
        Check = $Name
        Pass  = $Pass
        Detail = $Detail
    }
}

try {
    $live = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/health/live' -Method Get
    Add-Result -Name 'health-live' -Pass ($live.status -eq 'live') -Detail ($live | ConvertTo-Json -Compress)
}
catch {
    Add-Result -Name 'health-live' -Pass $false -Detail $_.Exception.Message
}

try {
    $ready = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/health/ready' -Method Get
    Add-Result -Name 'health-ready' -Pass ($ready.status -eq 'ready') -Detail ($ready | ConvertTo-Json -Compress)
}
catch {
    Add-Result -Name 'health-ready' -Pass $false -Detail $_.Exception.Message
}

$token = $null
$headers = @{}
$docId = $null
$convId = $null

try {
    $loginBody = @{ email = 'user@example.com'; password = 'securePassword123' } | ConvertTo-Json
    $login = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/auth/login' -Method Post -ContentType 'application/json' -Body $loginBody
    $token = $login.access_token
    if ($token) {
        $headers['Authorization'] = "Bearer $token"
    }
    Add-Result -Name 'auth-login' -Pass (![string]::IsNullOrWhiteSpace($token)) -Detail 'token issued'
}
catch {
    Add-Result -Name 'auth-login' -Pass $false -Detail $_.Exception.Message
}

try {
    Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/documents' -Method Get | Out-Null
    Add-Result -Name 'auth-guard-documents' -Pass $false -Detail 'unexpected success without token'
}
catch {
    if ($_.Exception.Response.StatusCode.Value__ -eq 401) {
        Add-Result -Name 'auth-guard-documents' -Pass $true -Detail '401 as expected'
    }
    else {
        Add-Result -Name 'auth-guard-documents' -Pass $false -Detail $_.Exception.Message
    }
}

if ($token) {
    try {
        $upload = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/documents/upload' -Method Post -Headers $headers -Form @{ file = Get-Item '.\docs\design-doc-v1.md' }
        $docId = $upload.document_id
        Add-Result -Name 'documents-upload' -Pass (![string]::IsNullOrWhiteSpace($docId)) -Detail ($upload | ConvertTo-Json -Compress)
    }
    catch {
        Add-Result -Name 'documents-upload' -Pass $false -Detail $_.Exception.Message
    }

    try {
        $docs = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/documents' -Method Get -Headers $headers
        $found = $false
        foreach ($d in $docs) {
            if ($d.document_id -eq $docId) {
                $found = $true
            }
        }
        Add-Result -Name 'documents-list' -Pass $found -Detail ($docs | ConvertTo-Json -Compress)
    }
    catch {
        Add-Result -Name 'documents-list' -Pass $false -Detail $_.Exception.Message
    }

    try {
        $chatBody = @{ query = 'Summarize the key points'; conversation_id = $null } | ConvertTo-Json
        $chat = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/chat/query' -Method Post -Headers $headers -ContentType 'application/json' -Body $chatBody
        $convId = $chat.conversation_id
        Add-Result -Name 'chat-query' -Pass (![string]::IsNullOrWhiteSpace($convId)) -Detail ($chat | ConvertTo-Json -Compress)
    }
    catch {
        Add-Result -Name 'chat-query' -Pass $false -Detail $_.Exception.Message
    }

    try {
        $emptyBody = @{ query = '   '; conversation_id = $null } | ConvertTo-Json
        Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/chat/query' -Method Post -Headers $headers -ContentType 'application/json' -Body $emptyBody | Out-Null
        Add-Result -Name 'chat-empty-query' -Pass $false -Detail 'unexpected success'
    }
    catch {
        if ($_.Exception.Response.StatusCode.Value__ -eq 400) {
            Add-Result -Name 'chat-empty-query' -Pass $true -Detail '400 as expected'
        }
        else {
            Add-Result -Name 'chat-empty-query' -Pass $false -Detail $_.Exception.Message
        }
    }

    if ($convId) {
        try {
            $list = Invoke-RestMethod -Uri 'http://localhost:8000/api/v1/conversations' -Method Get -Headers $headers
            $foundConv = $false
            foreach ($c in $list) {
                if ($c.conversation_id -eq $convId) {
                    $foundConv = $true
                }
            }
            Add-Result -Name 'conversations-list' -Pass $foundConv -Detail ($list | ConvertTo-Json -Compress)
        }
        catch {
            Add-Result -Name 'conversations-list' -Pass $false -Detail $_.Exception.Message
        }

        try {
            $detail = Invoke-RestMethod -Uri ("http://localhost:8000/api/v1/conversations/" + $convId) -Method Get -Headers $headers
            Add-Result -Name 'conversations-get' -Pass ($detail.conversation_id -eq $convId) -Detail ($detail | ConvertTo-Json -Compress)
        }
        catch {
            Add-Result -Name 'conversations-get' -Pass $false -Detail $_.Exception.Message
        }
    }

    if ($docId) {
        try {
            $del = Invoke-RestMethod -Uri ("http://localhost:8000/api/v1/documents/" + $docId) -Method Delete -Headers $headers
            Add-Result -Name 'documents-delete' -Pass ($del.message -eq 'deleted') -Detail ($del | ConvertTo-Json -Compress)
        }
        catch {
            Add-Result -Name 'documents-delete' -Pass $false -Detail $_.Exception.Message
        }
    }

    # Test chat stream with attachment (text-only first)
    try {
        $streamUrl = 'http://localhost:8000/api/v1/chat/stream'
        $streamParams = New-Object System.Collections.Generic.List[string]
        $streamParams.Add("query=What is this document about")
        $streamParams.Add("conversation_id=$convId")
        $streamQS = [System.String]::Join("&", $streamParams)
        $streamUri = "$streamUrl`?$streamQS"
        
        $response = Invoke-WebRequest -Uri $streamUri -Method Get -Headers $headers -ErrorAction Stop
        $streamContent = $response.Content
        
        $hasMetaEvent = $streamContent -match '"type"\s*:\s*"meta"'
        $hasChunkEvent = $streamContent -match '"type"\s*:\s*"chunk"'
        $hasDoneEvent = $streamContent -match '"type"\s*:\s*"done"'
        
        Add-Result -Name 'chat-stream-text-only' -Pass ($hasMetaEvent -and $hasChunkEvent -and $hasDoneEvent) -Detail "meta=$hasMetaEvent chunk=$hasChunkEvent done=$hasDoneEvent"
    }
    catch {
        Add-Result -Name 'chat-stream-text-only' -Pass $false -Detail $_.Exception.Message
    }

    # Test chat stream with attachment (multipart POST with file)
    try {
        # Create a temporary test file
        $testFile = Join-Path $env:TEMP "test-attachment.txt"
        Set-Content -Path $testFile -Value "This is a test document for attachment testing."
        
        $streamWithAttachUrl = 'http://localhost:8000/api/v1/chat/stream-with-attachment'
        $boundary = [System.Guid]::NewGuid().ToString()
        
        # Build multipart form data manually
        $bodyLines = @()
        $bodyLines += "--$boundary"
        $bodyLines += 'Content-Disposition: form-data; name="query"'
        $bodyLines += ""
        $bodyLines += "Analyze this document"
        $bodyLines += "--$boundary"
        $bodyLines += "Content-Disposition: form-data; name=`"file`"; filename=`"test-attachment.txt`""
        $bodyLines += "Content-Type: text/plain"
        $bodyLines += ""
        $bodyLines += (Get-Content -Path $testFile -Raw)
        $bodyLines += "--$boundary--"
        
        $body = [System.String]::Join("`r`n", $bodyLines)
        
        $response = Invoke-WebRequest -Uri $streamWithAttachUrl -Method Post -Headers @{
            Authorization = $headers['Authorization']
            "Content-Type" = "multipart/form-data; boundary=$boundary"
        } -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ErrorAction Stop
        
        $streamContent = $response.Content
        $hasMetaEvent = $streamContent -match '"type"\s*:\s*"meta"'
        $hasChunkEvent = $streamContent -match '"type"\s*:\s*"chunk"'
        $hasDoneEvent = $streamContent -match '"type"\s*:\s*"done"'
        
        Add-Result -Name 'chat-stream-with-attachment' -Pass ($hasMetaEvent -and $hasChunkEvent -and $hasDoneEvent) -Detail "meta=$hasMetaEvent chunk=$hasChunkEvent done=$hasDoneEvent"
        
        Remove-Item $testFile -Force -ErrorAction SilentlyContinue
    }
    catch {
        Add-Result -Name 'chat-stream-with-attachment' -Pass $false -Detail $_.Exception.Message
    }

    # Test invalid attachment extension rejection
    try {
        $testFile = Join-Path $env:TEMP "test-invalid.exe"
        Set-Content -Path $testFile -Value "Invalid file"
        
        $streamWithAttachUrl = 'http://localhost:8000/api/v1/chat/stream-with-attachment'
        $boundary = [System.Guid]::NewGuid().ToString()
        
        $bodyLines = @()
        $bodyLines += "--$boundary"
        $bodyLines += 'Content-Disposition: form-data; name="query"'
        $bodyLines += ""
        $bodyLines += "Test"
        $bodyLines += "--$boundary"
        $bodyLines += "Content-Disposition: form-data; name=`"file`"; filename=`"test-invalid.exe`""
        $bodyLines += "Content-Type: application/octet-stream"
        $bodyLines += ""
        $bodyLines += (Get-Content -Path $testFile -Raw)
        $bodyLines += "--$boundary--"
        
        $body = [System.String]::Join("`r`n", $bodyLines)
        
        try {
            Invoke-WebRequest -Uri $streamWithAttachUrl -Method Post -Headers @{
                Authorization = $headers['Authorization']
                "Content-Type" = "multipart/form-data; boundary=$boundary"
            } -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ErrorAction Stop | Out-Null
            Add-Result -Name 'attachment-invalid-ext-rejection' -Pass $false -Detail "Expected 400 but got success"
        }
        catch {
            $statusCode = $_.Exception.Response.StatusCode.Value__
            Add-Result -Name 'attachment-invalid-ext-rejection' -Pass ($statusCode -eq 400) -Detail "Got status $statusCode"
        }
        
        Remove-Item $testFile -Force -ErrorAction SilentlyContinue
    }
    catch {
        Add-Result -Name 'attachment-invalid-ext-rejection' -Pass $false -Detail $_.Exception.Message
    }
}

$results | Format-Table -AutoSize

$failed = @($results | Where-Object { -not $_.Pass })
if ($failed.Count -gt 0) {
    Write-Output "`nFAILED_CHECKS=$($failed.Count)"
    exit 1
}

Write-Output "`nFAILED_CHECKS=0"
