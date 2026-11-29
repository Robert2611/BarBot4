# Relays a Windows COM port to stdin/stdout, byte for byte.
#
# Used by board_link.py to reach the mainboard from WSL, where Windows COM
# ports (here: the Bluetooth serial port of the paired mainboard) can't be
# opened directly. Bytes read from stdin are written to the port, bytes from
# the port are written to stdout. Status lines go to stderr:
#   RELAY PID <pid>   as soon as the script runs
#   RELAY OPEN        once the port is open
# The relay closes the port and exits when stdin is closed.
param(
    [Parameter(Mandatory = $true)][string]$Port,
    [int]$Baud = 115200
)
$ErrorActionPreference = "Stop"
[Console]::Error.WriteLine("RELAY PID $PID")

$serial = New-Object System.IO.Ports.SerialPort $Port, $Baud
$serial.Open()
[Console]::Error.WriteLine("RELAY OPEN")

$stdout = [Console]::OpenStandardOutput()
$stdin = [Console]::OpenStandardInput()
$inBuffer = New-Object byte[] 1024
$portBuffer = New-Object byte[] 4096
$pendingRead = $stdin.ReadAsync($inBuffer, 0, $inBuffer.Length)
try {
    while ($true) {
        $idle = $true
        if ($pendingRead.IsCompleted) {
            $count = $pendingRead.Result
            if ($count -le 0) { break }
            $serial.Write($inBuffer, 0, $count)
            $pendingRead = $stdin.ReadAsync($inBuffer, 0, $inBuffer.Length)
            $idle = $false
        }
        $available = $serial.BytesToRead
        if ($available -gt 0) {
            $count = $serial.Read($portBuffer, 0, [Math]::Min($available, $portBuffer.Length))
            $stdout.Write($portBuffer, 0, $count)
            $stdout.Flush()
            $idle = $false
        }
        if ($idle) { Start-Sleep -Milliseconds 1 }
    }
}
finally {
    $serial.Close()
}
