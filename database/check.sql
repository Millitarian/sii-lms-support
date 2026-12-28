-- Exercise keys and constraints without leaving sample data.
BEGIN;
DO $$
DECLARE t bigint; d bigint; t2 bigint;
BEGIN
    INSERT INTO tickets(owner_ref,client_key) VALUES('demo',gen_random_uuid()) RETURNING id INTO t;
    INSERT INTO tickets(owner_ref,client_key) VALUES('second',gen_random_uuid()) RETURNING id INTO t2;
    INSERT INTO assignments(ticket_id,admin_ref) VALUES(t,'admin');
    INSERT INTO status_events(ticket_id,revision,status,actor_ref) VALUES(t,1,'open','demo');
    INSERT INTO articles VALUES('demo-article',1,'student','sample',true);
    INSERT INTO decisions(ticket_id,revision,request_id,suggested_route,applied_route,priority,reason,model_version,elapsed_ms)
        VALUES(t,1,gen_random_uuid(),'answer','answer','normal','article','stub',12) RETURNING id INTO d;
    INSERT INTO decision_sources VALUES(d,'demo-article',1);
    INSERT INTO messages(ticket_id,author,body,decision_id) VALUES(t,'assistant','sample answer',d);
    BEGIN
        INSERT INTO assignments(ticket_id,admin_ref) VALUES(t,'second');
        RAISE EXCEPTION 'duplicate assignment';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO decision_sources VALUES(d,'demo-article',2);
        RAISE EXCEPTION 'missing source version';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO messages(ticket_id,author,body,decision_id) VALUES(t2,'assistant','wrong ticket',d);
        RAISE EXCEPTION 'decision attached across tickets';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        UPDATE tickets SET status='pending' WHERE id=t;
        RAISE EXCEPTION 'unexpected third state';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
ROLLBACK;
