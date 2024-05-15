using System.Collections.Generic;
using Microsoft.EntityFrameworkCore;

namespace Comp305Project.Models
{
    public class MyContext : DbContext
    {
        // Connection Strings 

        private String ConnectionString = @"Server=.\MSSQLSERVER3;database=Comp305;uid=Comp;pwd=Password123$;TrustServerCertificate=true;";
        // Computer lab String 
        // @"Server=.\MSSWLSERVER03;database=Comp405;uid=Comp;pwd=Password123$;"

        // @"Server=.\MSSQLSERVER3;database=Comp405;uid=Comp;pwd=Password123$;"

        // Logger Declorations
        private static ILoggerFactory __oILoggerFactory = null;

        // Model sets/Lists
        public DbSet<ProductModel> Product { get; set; }
        public DbSet<ProductLocationModel> productLocations { get; set; }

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
            optionsBuilder.UseSqlServer(ConnectionString, options =>
            {
                options.EnableRetryOnFailure();
            });
        }
    }
}
