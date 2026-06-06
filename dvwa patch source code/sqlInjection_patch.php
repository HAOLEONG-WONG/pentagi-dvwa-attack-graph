<?php

if ( isset( $_REQUEST['Submit'] ) ) {

    $id = $_REQUEST['id'];

    if ( !is_numeric($id) || intval($id) != $id || $id <= 0 ) {
        echo "<pre>Invalid ID.</pre>";
        exit;
    }

    $stmt = mysqli_prepare(
        $GLOBALS["___mysqli_ston"],
        "SELECT first_name, last_name FROM users WHERE user_id = ?"
    );

    mysqli_stmt_bind_param($stmt, "i", $id);
    mysqli_stmt_execute($stmt);
    mysqli_stmt_bind_result($stmt, $first, $last);

    while ( mysqli_stmt_fetch($stmt) ) {
        echo "<pre>ID: {$id}<br />First name: {$first}<br />Surname: {$last}</pre>";
    }

    mysqli_stmt_close($stmt);
    mysqli_close($GLOBALS["___mysqli_ston"]);
}

?>
