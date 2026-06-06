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
}

$results | Format-Table -AutoSize

$failed = @($results | Where-Object { -not $_.Pass })
if ($failed.Count -gt 0) {
    Write-Output "`nFAILED_CHECKS=$($failed.Count)"
    exit 1
}

Write-Output "`nFAILED_CHECKS=0"
