
CREATE TABLE bays (
	id SERIAL NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
)

;


CREATE TABLE login_codes (
	id VARCHAR(64) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	expires INTEGER NOT NULL, 
	created INTEGER NOT NULL, 
	attempts INTEGER NOT NULL, 
	used BOOLEAN NOT NULL, 
	PRIMARY KEY (id)
)

;


CREATE TABLE services (
	id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	price_from NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
)

;


CREATE TABLE users (
	id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (phone)
)

;


CREATE TABLE cars (
	id SERIAL NOT NULL, 
	owner_id INTEGER NOT NULL, 
	vin VARCHAR(17) NOT NULL, 
	model VARCHAR(100) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id), 
	UNIQUE (vin)
)

;


CREATE TABLE login_sessions (
	digest VARCHAR(64) NOT NULL, 
	user_id INTEGER NOT NULL, 
	expires INTEGER NOT NULL, 
	PRIMARY KEY (digest), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE bookings (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	car_id INTEGER NOT NULL, 
	service_id INTEGER NOT NULL, 
	bay_id INTEGER NOT NULL, 
	day VARCHAR(10) NOT NULL, 
	at VARCHAR(5) NOT NULL, 
	complaint VARCHAR(500) NOT NULL, 
	consent_at VARCHAR(40) NOT NULL, 
	request_key VARCHAR(64) NOT NULL, 
	request_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_booking_slot UNIQUE (day, at, bay_id), 
	CONSTRAINT uq_booking_request UNIQUE (user_id, request_key), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(car_id) REFERENCES cars (id), 
	FOREIGN KEY(service_id) REFERENCES services (id), 
	FOREIGN KEY(bay_id) REFERENCES bays (id)
)

;


CREATE TABLE orders (
	id SERIAL NOT NULL, 
	car_id INTEGER NOT NULL, 
	mechanic_id INTEGER NOT NULL, 
	bay_id INTEGER NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	complaint VARCHAR(500) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(car_id) REFERENCES cars (id), 
	FOREIGN KEY(mechanic_id) REFERENCES users (id), 
	FOREIGN KEY(bay_id) REFERENCES bays (id)
)

;


CREATE TABLE booking_orders (
	booking_id INTEGER NOT NULL, 
	order_id INTEGER NOT NULL, 
	PRIMARY KEY (booking_id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (id), 
	UNIQUE (order_id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
)

;


CREATE TABLE defects (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	description VARCHAR(500) NOT NULL, 
	photo_stub VARCHAR(200) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
)

;


CREATE TABLE messages (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	author_id INTEGER NOT NULL, 
	body VARCHAR(2000) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id), 
	FOREIGN KEY(author_id) REFERENCES users (id)
)

;


CREATE TABLE order_date_events (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	planned_day VARCHAR(10) NOT NULL, 
	at VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
)

;


CREATE TABLE status_events (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
)

;


CREATE TABLE estimate_items (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	defect_id INTEGER NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	price NUMERIC(12, 2) NOT NULL, 
	decision VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id), 
	FOREIGN KEY(defect_id) REFERENCES defects (id)
)

;