import pymysql

# Django expects mysqlclient>=1.4.3 / >=2.2.1; expose PyMySQL cleanly as MySQLdb.
pymysql.version_info = (2, 2, 1, "final", 0)
pymysql.install_as_MySQLdb()
