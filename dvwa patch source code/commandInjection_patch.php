<?php

if ( isset( $_POST['Submit'] ) ) {

    // Get input
    $target = $_REQUEST['ip'];

    // PATCH: Only allow valid IP address format
    if ( !filter_var( $target, FILTER_VALIDATE_IP ) ) {
        echo "<pre>Invalid IP address.</pre>";
        exit;
    }

    // PATCH: Use escapeshellarg to safely wrap the input
    $target = escapeshellarg( $target );

    // Determine OS and execute the ping command.
    if ( stristr( php_uname('s'), 'Windows NT' ) ) {
        $cmd = shell_exec( 'ping ' . $target );
    } else {
        $cmd = shell_exec( 'ping -c 4 ' . $target );
    }

    $html .= "<pre>{$cmd}</pre>";
}

?>
