using System.Collections.Generic;
using Microsoft.EntityFrameworkCore;

namespace Comp305Project.Models
{
    public class MyContext : DbContext
    {
        // Connection Strings 

        private String ConnectionString = @"Server=.\MSSWLSERVER03;database=Comp305;uid=Comp;pwd=Password1234$;TrustServerCertificate=true;";
        // Computer lab String 
        // @"Server=.\MSSWLSERVER03;database=Comp405;uid=Comp;pwd=Password123$;"
        // Home String
        //@"Server=.\MSI;database=Comp405;uid=Comp;pwd=Password123$;"
        // Logger Declorations
        private static ILoggerFactory __oILoggerFactory = null;

        // Model sets/Lists
        public DbSet<ProductModel> products { get; set; }

        private ILoggerFactory GetLoggerFactory()
        {
            if (__oILoggerFactory == null)
            {
                IServiceCollection serviceCollection = new ServiceCollection();
                serviceCollection.AddLogging(builder =>
                       builder.AddConsole()
                              //.AddProvider(this) // uncomment to send to c:\temp\sql.sql
                              // Only filter on database commands sent to the database.
                              // Remove this filter if you need more.
                              .AddFilter(DbLoggerCategory.Database.Command.Name,
                                         LogLevel.Information));
                __oILoggerFactory = serviceCollection.BuildServiceProvider()
                        .GetService<ILoggerFactory>();
            }
            return __oILoggerFactory;
        }


        protected override void OnConfiguring(DbContextOptionsBuilder optionsBuilder)
        {
            optionsBuilder.UseLoggerFactory(GetLoggerFactory());
            optionsBuilder.UseSqlServer(ConnectionString);
        }
    }
}
